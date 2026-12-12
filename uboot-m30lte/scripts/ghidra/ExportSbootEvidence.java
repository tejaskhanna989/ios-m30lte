// @category M30
// @menupath Tools.M30.Export S-Boot Evidence
// Headless-safe Ghidra post-script: exports bounded, machine-readable evidence
// about Android header parsing, signature call graph, boot-mode branches,
// kernel handoff, and alternate payload anchors.
// Usage (headless): -postScript ExportSbootEvidence.java /tmp/ghout

import ghidra.app.script.GhidraScript;
import ghidra.program.disassemble.Disassembler;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.mem.Memory;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceIterator;
import ghidra.program.model.symbol.Symbol;
import ghidra.program.model.symbol.SymbolIterator;
import ghidra.program.model.symbol.SymbolTable;
import ghidra.program.model.symbol.SymbolType;

import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public class ExportSbootEvidence extends GhidraScript {

    private static final String[] REQUIRED_ANCHORS = {
        "ANDROID!",
        "boot.img",
        "recovery.img",
        "kernel size = 0x%x, ramdisk size = 0x%x",
        "Invalid DT LENGTH!",
        "loading boot image from %d..",
        "Starting kernel",
        "Verify_Signature_With_Signingtype",
        "pit_check_signature",
        "pit_check_system_signature"
    };

    // Optional anchors: reported when present, never required by the validator.
    // The BOOTING TIME / Skip updating / Locked entries are diagnostic: they
    // are known ADRP+ADD targets, so nonzero xrefs there prove the reference
    // pipeline works and the required anchors are simply not ADRP targets.
    private static final String[] OPTIONAL_ANCHORS = {
        "BOOTING TIME", "Skip updating device tree", "Locked", "Starting kernel at",
        "fastboot", "Fastboot", "FASTBOOT",
        "download mode", "Download mode", "DOWNLOAD MODE",
        "ramdisk", "dtbo", "vendor_boot", "init_boot",
        "odin", "Odin", "ODIN",
        "U-Boot", "u-boot", "uboot", "U_BOOT",
        "secure boot", "Secure Boot", "signature", "Signature",
        "eret", "EL2", "EL1", "smc", "SMC",
        "boot mode", "boot_mode", "Boot mode",
        "reboot", "reason", "LPM", "charge", "charger"
    };

    @Override
    protected void run() throws Exception {
        String outDir = "/tmp/ghout";
        String[] args = getScriptArgs();
        if (args != null && args.length > 0 && args[0] != null && !args[0].isEmpty()) {
            outDir = args[0];
        }
        File dir = new File(outDir);
        dir.mkdirs();

        // BinaryLoader imports raw bytes without a defined entry point, so a
        // fresh project may contain no instructions. Disassemble at the image
        // base once (bounded) so entry evidence exists. Real headers/vectors
        // are not skipped; only the base address is seeded.
        ensureEntryDisassembly();

        Map<String, Object> root = new LinkedHashMap<String, Object>();
        root.put("schema", "m30-sboot-ghidra-evidence-v1");
        root.put("program", currentProgram.getName());
        root.put("language", currentProgram.getLanguageID().getIdAsString());
        root.put("imageBase", "0x" + currentProgram.getMinAddress().toString());
        root.put("minAddress", "0x" + currentProgram.getMinAddress().toString());
        root.put("maxAddress", "0x" + currentProgram.getMaxAddress().toString());
        root.put("programSha256", sha256Program());

        List<Map<String, Object>> anchors = new ArrayList<Map<String, Object>>();
        for (String s : REQUIRED_ANCHORS) {
            anchors.add(findAnchor(s));
        }
        root.put("anchors", anchors);

        List<Map<String, Object>> optional = new ArrayList<Map<String, Object>>();
        for (String s : OPTIONAL_ANCHORS) {
            optional.add(findAnchor(s));
        }
        root.put("optionalAnchors", optional);

        root.put("entryInstructions", headInstructions(32));

        List<Map<String, Object>> sigFuncs = new ArrayList<Map<String, Object>>();
        sigFuncs.add(functionEvidence("Verify_Signature_With_Signingtype"));
        sigFuncs.add(functionEvidence("pit_check_signature"));
        sigFuncs.add(functionEvidence("pit_check_system_signature"));
        root.put("signatureFunctions", sigFuncs);

        root.put("handoffAnchor", functionEvidence("Starting kernel"));
        Function handoffFn = findFunctionForString("Starting kernel");
        String handoffFnAnchor = "Starting kernel";
        if (handoffFn == null) {
            // "Starting kernel" is only reachable via the runtime string
            // pool (no direct reference). Fall back to the BOOTING TIME
            // print site in the same boot path, which does resolve.
            handoffFn = findFunctionForString("BOOTING TIME");
            handoffFnAnchor = "BOOTING TIME (fallback)";
        }
        root.put("handoffFunctionAnchor", handoffFnAnchor);
        Instruction handoffLast = handoffFn == null ? null : lastInstruction(handoffFn);
        root.put("handoffFunction", handoffFn == null ? null : functionSummary(handoffFn));
        root.put("handoffWindow", handoffFn == null ? new ArrayList<Map<String, Object>>() : tailInstructions(handoffFn, 64));
        root.put("handoffLastInstruction", handoffLast == null ? null : instructionMap(handoffLast));
        root.put("handoffScan", handoffScanEvidence());
        root.put("kernelStartCandidates", kernelStartCandidates());
        root.put("bootFlowFunctions", bootFlowFunctions());
        root.put("anchorWindows", anchorWindows());
        root.put("cryptoConstantSites", cryptoConstantSites());
        root.put("cryptoSiteFunctions", cryptoSiteFunctions());
        root.put("cryptoTableXrefs", cryptoTableXrefs());
        root.put("handoffCalleesDeep", handoffCalleesDeep());
        root.put("gotSlotXrefs", gotSlotXrefs());
        root.put("tablePageSites", tablePageSites());
        root.put("gotPageSites", gotPageSites());
        root.put("gotRelativeReconstruction", gotRelativeReconstruction());
        root.put("pointerTableScan", pointerTableScan());
        root.put("entryRefScan", entryRefScan());
        root.put("slotRelativeScan", slotRelativeScan());

        root.put("indirectControlFlow", scanIndirectControlFlow());

        File json = new File(dir, "sboot_evidence.json");
        writeFile(json, toJson(root));

        File txt = new File(dir, "sboot_evidence.txt");
        writeFile(txt, toText(root));

        println("Wrote " + json.getAbsolutePath());
        println("Wrote " + txt.getAbsolutePath());
    }

    private void ensureEntryDisassembly() throws Exception {
        Address min = currentProgram.getMinAddress();
        if (min == null || currentProgram.getListing().getInstructionAt(min) != null) {
            return;
        }
        Disassembler dis = Disassembler.getDisassembler(currentProgram, monitor, null);
        dis.disassemble(min, null);
    }

    private Map<String, Object> findAnchor(String needle) throws Exception {        Map<String, Object> m = new LinkedHashMap<String, Object>();
        m.put("string", needle);
        Address addr = findAscii(needle);
        if (addr == null) {
            m.put("found", Boolean.FALSE);
            return m;
        }
        m.put("found", Boolean.TRUE);
        m.put("fileOffset", off(addr));
        m.put("address", "0x" + addr.toString());

        List<Map<String, Object>> refs = new ArrayList<Map<String, Object>>();
        ReferenceIterator it = currentProgram.getReferenceManager().getReferencesTo(addr);
        int n = 0;
        while (it.hasNext() && n < 32) {
            Reference r = it.next();
            Address from = r.getFromAddress();
            Map<String, Object> rr = new LinkedHashMap<String, Object>();
            rr.put("from", "0x" + from.toString());
            rr.put("fromOffset", off(from));
            rr.put("type", r.getReferenceType().getName());
            Function f = currentProgram.getFunctionManager().getFunctionContaining(from);
            if (f != null) {
                rr.put("function", f.getName());
                rr.put("functionEntry", "0x" + f.getEntryPoint().toString());
                rr.put("functionEntryOffset", off(f.getEntryPoint()));
            }
            refs.add(rr);
            n++;
        }
        // The reference manager only sees what auto-analysis disassembled,
        // which misses most of a raw BinaryLoader image. Merge in a direct
        // ADRP+ADD scan: ADRP page targets are PC-relative, so the scan is
        // independent of the (unknown) link base when expressed in file
        // offsets. This is evidence of addressing intent, not a proof that
        // the site executes.
        List<String> seenFrom = new ArrayList<String>();
        for (Map<String, Object> r : refs) {
            seenFrom.add((String) r.get("fromOffset"));
        }
        long targetOff = addr.subtract(currentProgram.getMinAddress());
        for (Long pc : adrpAddXrefs(targetOff)) {
            String fromOff = String.format("0x%x", pc.longValue());
            if (seenFrom.contains(fromOff)) {
                continue;
            }
            Map<String, Object> rr = new LinkedHashMap<String, Object>();
            rr.put("from", "0x" + currentProgram.getMinAddress().add(pc.longValue()).toString());
            rr.put("fromOffset", fromOff);
            rr.put("type", "ADRP+ADD scan (base-independent)");
            refs.add(rr);
            seenFrom.add(fromOff);
        }
        m.put("xrefs", refs);
        m.put("xrefCount", Integer.valueOf(refs.size()));
        return m;
    }

    private Address findAscii(String needle) throws Exception {
        Memory mem = currentProgram.getMemory();
        byte[] pat = needle.getBytes(StandardCharsets.US_ASCII);
        Address start = mem.getMinAddress();
        return mem.findBytes(start, pat, null, true, monitor);
    }

    private int wordAt(long fileOff) throws Exception {
        byte[] b = new byte[4];
        currentProgram.getMemory().getBytes(currentProgram.getMinAddress().add(fileOff), b, 0, 4);
        return (b[0] & 0xff) | ((b[1] & 0xff) << 8) | ((b[2] & 0xff) << 16) | ((b[3] & 0xff) << 24);
    }

    // All instruction offsets whose ADRP+ADD pair computes targetOffset,
    // with PC expressed as a file offset (image base cancels out).
    private List<Long> adrpAddXrefs(long targetOffset) throws Exception {
        List<Long> out = new ArrayList<Long>();
        long size = currentProgram.getMaxAddress().subtract(currentProgram.getMinAddress()) + 1;
        long targetPage = targetOffset & ~0xfffl;
        for (long pc = 0; pc + 4 <= size; pc += 4) {
            int w = wordAt(pc);
            if ((w & 0x9f000000) != 0x90000000) {
                continue;
            }
            int rd = w & 0x1f;
            long imm = (((long) ((w >>> 5) & 0x7ffff)) << 2) | ((w >>> 29) & 0x3);
            if ((imm & (1l << 20)) != 0) {
                imm -= (1l << 21);
            }
            long page = (pc & ~0xfffl) + imm * 4096l;
            if (page != targetPage) {
                continue;
            }
            for (int k = 1; k <= 4 && pc + 4l * k + 4 <= size; k++) {
                int w2 = wordAt(pc + 4l * k);
                if ((w2 & 0xff800000) != 0x91000000 || ((w2 >>> 22) & 1) != 0) {
                    continue;
                }
                int rn = (w2 >>> 5) & 0x1f;
                long imm12 = (w2 >>> 10) & 0xfff;
                if (rn == rd && imm12 == (targetOffset & 0xfff)) {
                    out.add(Long.valueOf(pc));
                    break;
                }
            }
        }
        return out;
    }

    private Map<String, Object> handoffScanEvidence() throws Exception {
        Map<String, Object> m = new LinkedHashMap<String, Object>();
        // "Starting kernel" has no direct ADRP+ADD reference in the real
        // binary (accessed via a runtime string pool), so fall back to the
        // BOOTING TIME print site, which is in the same boot path and does
        // resolve. Record which anchor was used.
        String anchor = "Starting kernel";
        Address strAddr = findAscii(anchor);
        List<Long> refs = strAddr == null ? new ArrayList<Long>()
                : adrpAddXrefs(strAddr.subtract(currentProgram.getMinAddress()));
        if (refs.isEmpty()) {
            anchor = "BOOTING TIME";
            strAddr = findAscii(anchor);
            refs = strAddr == null ? new ArrayList<Long>()
                    : adrpAddXrefs(strAddr.subtract(currentProgram.getMinAddress()));
        }
        m.put("anchorUsed", anchor);
        List<Map<String, Object>> refMaps = new ArrayList<Map<String, Object>>();
        for (Long pc : refs) {
            Map<String, Object> r = new LinkedHashMap<String, Object>();
            r.put("fromOffset", String.format("0x%x", pc.longValue()));
            refMaps.add(r);
        }
        m.put("adrpRefs", refMaps);
        List<Map<String, Object>> window = new ArrayList<Map<String, Object>>();
        if (!refs.isEmpty()) {
            long center = refs.get(0).longValue();
            long startOff = Math.max(0, center - 0x40);
            Address start = currentProgram.getMinAddress().add(startOff);
            Disassembler dis = Disassembler.getDisassembler(currentProgram, monitor, null);
            dis.disassemble(start, null);
            InstructionIterator ii = currentProgram.getListing().getInstructions(start, true);
            while (ii.hasNext() && window.size() < 160) {
                Instruction ins = ii.next();
                long off = ins.getAddress().subtract(currentProgram.getMinAddress());
                if (off > center + 0xc0) {
                    break;
                }
                window.add(instructionMap(ins));
            }
        }
        m.put("window", window);
        return m;
    }

    private Function findFunctionForString(String needle) throws Exception {
        Address strAddr = findAscii(needle);
        if (strAddr == null) {
            return null;
        }
        ReferenceIterator it = currentProgram.getReferenceManager().getReferencesTo(strAddr);
        while (it.hasNext()) {
            Function f = currentProgram.getFunctionManager().getFunctionContaining(it.next().getFromAddress());
            if (f != null) {
                return f;
            }
        }
        return null;
    }

    private Map<String, Object> functionEvidence(String nameHint) throws Exception {
        Map<String, Object> m = new LinkedHashMap<String, Object>();
        m.put("nameHint", nameHint);
        Function fn = findFunctionByName(nameHint);
        Address strAddr = findAscii(nameHint);
        if (strAddr != null) {
            m.put("stringOffset", off(strAddr));
            if (fn == null) {
                ReferenceIterator it = currentProgram.getReferenceManager().getReferencesTo(strAddr);
                while (it.hasNext() && fn == null) {
                    Reference r = it.next();
                    fn = currentProgram.getFunctionManager().getFunctionContaining(r.getFromAddress());
                }
                if (fn != null) {
                    m.put("resolvedVia", "xref-to-string");
                }
            } else {
                m.put("resolvedVia", "symbol");
            }
        }
        if (fn == null) {
            m.put("found", Boolean.FALSE);
            return m;
        }
        m.put("found", Boolean.TRUE);
        m.put("name", fn.getName());
        m.put("entry", "0x" + fn.getEntryPoint().toString());
        m.put("entryOffset", off(fn.getEntryPoint()));
        m.put("bodySize", (int) fn.getBody().getNumAddresses());

        List<Map<String, Object>> callers = new ArrayList<Map<String, Object>>();
        ReferenceIterator refs = currentProgram.getReferenceManager().getReferencesTo(fn.getEntryPoint());
        int n = 0;
        while (refs.hasNext() && n < 32) {
            Reference r = refs.next();
            if (r.getReferenceType().isCall() || r.getReferenceType().isJump()) {
                Map<String, Object> c = new LinkedHashMap<String, Object>();
                c.put("from", "0x" + r.getFromAddress().toString());
                c.put("fromOffset", off(r.getFromAddress()));
                c.put("type", r.getReferenceType().getName());
                Function cf = currentProgram.getFunctionManager().getFunctionContaining(r.getFromAddress());
                if (cf != null) {
                    c.put("caller", cf.getName());
                    c.put("callerEntryOffset", off(cf.getEntryPoint()));
                }
                callers.add(c);
                n++;
            }
        }
        m.put("callers", callers);
        m.put("callSiteContext", callSiteContext(fn));

        List<String> insns = new ArrayList<String>();
        Listing listing = currentProgram.getListing();
        InstructionIterator ii = listing.getInstructions(fn.getBody(), true);
        int c = 0;
        while (ii.hasNext() && c < 48) {
            Instruction ins = ii.next();
            insns.add(off(ins.getAddress()) + ": " + ins.toString());
            c++;
        }
        m.put("instructions", insns);
        m.put("returns", summarizeReturns(fn));
        return m;
    }

    private Map<String, Object> functionSummary(Function fn) {
        Map<String, Object> m = new LinkedHashMap<String, Object>();
        m.put("name", fn.getName());
        m.put("entry", "0x" + fn.getEntryPoint().toString());
        m.put("entryOffset", off(fn.getEntryPoint()));
        m.put("bodySize", (int) fn.getBody().getNumAddresses());
        m.put("returns", summarizeReturns(fn));
        return m;
    }

    private List<Map<String, Object>> callSiteContext(Function fn) {
        List<Map<String, Object>> out = new ArrayList<Map<String, Object>>();
        Listing listing = currentProgram.getListing();
        ReferenceIterator refs = currentProgram.getReferenceManager().getReferencesTo(fn.getEntryPoint());
        while (refs.hasNext() && out.size() < 16) {
            Reference r = refs.next();
            if (!(r.getReferenceType().isCall() || r.getReferenceType().isJump())) {
                continue;
            }
            Address from = r.getFromAddress();
            Map<String, Object> m = new LinkedHashMap<String, Object>();
            m.put("from", "0x" + from.toString());
            m.put("fromOffset", off(from));
            m.put("type", r.getReferenceType().getName());
            Function caller = currentProgram.getFunctionManager().getFunctionContaining(from);
            if (caller != null) {
                m.put("caller", caller.getName());
                m.put("callerEntryOffset", off(caller.getEntryPoint()));
            }

            List<Map<String, Object>> before = new ArrayList<Map<String, Object>>();
            Instruction cur = listing.getInstructionBefore(from);
            while (cur != null && before.size() < 6) {
                before.add(0, instructionMap(cur));
                cur = listing.getInstructionBefore(cur.getAddress());
            }
            List<Map<String, Object>> after = new ArrayList<Map<String, Object>>();
            cur = listing.getInstructionAfter(from);
            while (cur != null && after.size() < 8) {
                after.add(instructionMap(cur));
                cur = listing.getInstructionAfter(cur.getAddress());
            }
            m.put("before", before);
            m.put("after", after);
            out.add(m);
        }
        return out;
    }

    private Map<String, Object> summarizeReturns(Function fn) {
        Map<String, Object> r = new LinkedHashMap<String, Object>();
        int rets = 0;
        int br = 0;
        Listing listing = currentProgram.getListing();
        InstructionIterator ii = listing.getInstructions(fn.getBody(), true);
        while (ii.hasNext()) {
            Instruction ins = ii.next();
            String mnem = ins.getMnemonicString().toLowerCase();
            if (mnem.equals("ret")) {
                rets++;
            }
            if (mnem.startsWith("b.") || mnem.equals("cbz") || mnem.equals("cbnz") || mnem.equals("tbz") || mnem.equals("tbnz")) {
                br++;
            }
        }
        r.put("retCount", Integer.valueOf(rets));
        r.put("conditionalBranchCount", Integer.valueOf(br));
        return r;
    }

    private Function findFunctionByName(String name) {
        SymbolTable st = currentProgram.getSymbolTable();
        SymbolIterator it = st.getSymbolIterator();
        while (it.hasNext()) {
            Symbol s = it.next();
            if (name.equals(s.getName()) && s.getSymbolType() == SymbolType.FUNCTION) {
                return currentProgram.getFunctionManager().getFunctionAt(s.getAddress());
            }
        }
        return null;
    }

    private List<Map<String, Object>> headInstructions(int limit) {
        List<Map<String, Object>> out = new ArrayList<Map<String, Object>>();
        InstructionIterator it = currentProgram.getListing().getInstructions(currentProgram.getMinAddress(), true);
        while (it.hasNext() && out.size() < limit) {
            out.add(instructionMap(it.next()));
        }
        return out;
    }

    private List<Map<String, Object>> tailInstructions(Function fn, int limit) {
        List<Instruction> buf = new ArrayList<Instruction>();
        InstructionIterator it = currentProgram.getListing().getInstructions(fn.getBody(), true);
        while (it.hasNext()) {
            if (buf.size() == limit) {
                buf.remove(0);
            }
            buf.add(it.next());
        }
        List<Map<String, Object>> out = new ArrayList<Map<String, Object>>();
        for (Instruction ins : buf) {
            out.add(instructionMap(ins));
        }
        return out;
    }

    private Instruction lastInstruction(Function fn) {
        Instruction last = null;
        InstructionIterator it = currentProgram.getListing().getInstructions(fn.getBody(), true);
        while (it.hasNext()) {
            last = it.next();
        }
        return last;
    }

    private Map<String, Object> instructionMap(Instruction ins) {
        Map<String, Object> m = new LinkedHashMap<String, Object>();
        m.put("offset", off(ins.getAddress()));
        m.put("address", "0x" + ins.getAddress().toString());
        m.put("instruction", ins.toString());
        return m;
    }

    // Locate likely kernel-start jumps: the most-called direct target is
    // treated as the printf-like logger; export windows where an indirect
    // branch (blr/br) follows a call to it within 40 instructions. These
    // are candidates only -- the exporter makes no claim which one (if any)
    // is the kernel entry; register setup in the window is the evidence.
    private Map<String, Object> kernelStartCandidates() {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        Listing listing = currentProgram.getListing();
        // Pass 1: most frequent direct-call target.
        java.util.Map<String, Integer> counts = new java.util.HashMap<String, Integer>();
        java.util.Map<String, Address> byKey = new java.util.HashMap<String, Address>();
        InstructionIterator scan = listing.getInstructions(true);
        while (scan.hasNext()) {
            Instruction ins = scan.next();
            if (ins.getFlowType().isCall()) {
                for (Reference r : ins.getReferencesFrom()) {
                    if (r.getReferenceType().isCall() && r.getToAddress() != null) {
                        String key = r.getToAddress().toString();
                        counts.put(key, Integer.valueOf(counts.getOrDefault(key, Integer.valueOf(0)).intValue() + 1));
                        byKey.put(key, r.getToAddress());
                    }
                }
            }
        }
        String bestKey = null;
        int best = -1;
        for (java.util.Map.Entry<String, Integer> e : counts.entrySet()) {
            if (e.getValue().intValue() > best) {
                best = e.getValue().intValue();
                bestKey = e.getKey();
            }
        }
        List<Map<String, Object>> candidates = new ArrayList<Map<String, Object>>();
        if (bestKey != null) {
            Address printfAddr = byKey.get(bestKey);
            out.put("printfLikeOffset", off(printfAddr));
            out.put("printfLikeCallCount", Integer.valueOf(best));
            // Pass 2: printf call -> indirect branch within 40 instructions.
            java.util.Deque<Instruction> ring = new java.util.ArrayDeque<Instruction>();
            InstructionIterator it = listing.getInstructions(true);
            long lastPrintfIdx = -1000000;
            String lastPrintfOff = null;
            java.util.List<Instruction> lastPrintfWindow = null;
            long idx = 0;
            java.util.Set<String> seenBranch = new java.util.HashSet<String>();
            while (it.hasNext() && candidates.size() < 24) {
                Instruction ins = it.next();
                String mnem = ins.getMnemonicString().toLowerCase();
                boolean isPrintfCall = false;
                if (ins.getFlowType().isCall()) {
                    for (Reference r : ins.getReferencesFrom()) {
                        if (r.getReferenceType().isCall() && printfAddr.equals(r.getToAddress())) {
                            isPrintfCall = true;
                        }
                    }
                }
                ring.addLast(ins);
                while (ring.size() > 56) {
                    ring.removeFirst();
                }
                if (isPrintfCall) {
                    lastPrintfIdx = idx;
                    lastPrintfOff = off(ins.getAddress());
                    lastPrintfWindow = new ArrayList<Instruction>(ring);
                } else if ((mnem.equals("blr") || mnem.equals("br"))
                        && idx - lastPrintfIdx <= 40 && lastPrintfWindow != null) {
                    String branchOff = off(ins.getAddress());
                    if (!seenBranch.contains(branchOff)) {
                        seenBranch.add(branchOff);
                        Map<String, Object> cand = new LinkedHashMap<String, Object>();
                        cand.put("printfOffset", lastPrintfOff);
                        cand.put("branchOffset", branchOff);
                        cand.put("branchInstruction", ins.toString());
                        cand.put("distanceInstructions", Long.valueOf(idx - lastPrintfIdx));
                        List<Map<String, Object>> win = new ArrayList<Map<String, Object>>();
                        cand.put("window", win);
                        for (Instruction w : lastPrintfWindow) {
                            win.add(instructionMap(w));
                        }
                        win.add(instructionMap(ins));
                        candidates.add(cand);
                    }
                    lastPrintfWindow = null;
                }
                idx++;
            }
        }
        out.put("candidates", candidates);
        return out;
    }

    // Bounded call-graph slice over the boot-flow code cluster (file offsets
    // 0x60000..0x72000, which contains the logging helpers and boot-reason
    // dispatch identified in earlier exports). For each function: entry,
    // body size, direct callees, and calls to the two most-called targets
    // (printf-like / snprintf-like). This is sweep-disassembly evidence:
    // function boundaries come from the sweep preScript, so entries in data
    // regions may be spurious -- callers/callees are still recorded as-is.

    // Bounded disassembly windows around the code that references the
    // Android-header parser / size-validation / handoff string anchors.
    // For each xref PC: containing sweep-function (if any), its direct
    // callees, and a [pc-0x80, pc+0x180] instruction window. This is the
    // evidence from which header field offsets, magic/size checks and
    // failure branches are read -- addresses only, no interpretation.

    // ADRP + immediate/register-offset LDR/STR xrefs to a table target.
    private List<Long> adrpLoadXrefs(long targetOffset) throws Exception {
        List<Long> out = new ArrayList<Long>();
        long size = currentProgram.getMaxAddress().subtract(currentProgram.getMinAddress()) + 1;
        long targetPage = targetOffset & ~0xfffl;
        for (long pc = 0; pc + 4 <= size; pc += 4) {
            int w = wordAt(pc);
            if ((w & 0x9f000000) != 0x90000000) {
                continue;
            }
            int rd = w & 0x1f;
            long imm = (((long) ((w >>> 5) & 0x7ffff)) << 2) | ((w >>> 29) & 0x3);
            if ((imm & (1l << 20)) != 0) {
                imm -= (1l << 21);
            }
            long page = (pc & ~0xfffl) + imm * 4096l;
            if (page != targetPage) {
                continue;
            }
            for (int k = 1; k <= 4 && pc + 4l * k + 4 <= size; k++) {
                int w2 = wordAt(pc + 4l * k);
                int rn = (w2 >>> 5) & 0x1f;
                if (rn != rd) {
                    continue;
                }
                int cls = w2 & 0xffc00000;
                boolean immForm = (cls == 0xb9400000 || cls == 0xf9400000
                        || cls == 0xb9000000 || cls == 0xf9000000);
                boolean regForm = ((w2 & 0xffe00c00) == 0xb8600000
                        || (w2 & 0xffe00c00) == 0xf8600000
                        || (w2 & 0xffe00c00) == 0xb8200000
                        || (w2 & 0xffe00c00) == 0xf8200000);
                if (immForm) {
                    long imm12 = (w2 >>> 10) & 0xfff;
                    int shift = (w2 >>> 30) & 0x3;
                    if (page + (imm12 << shift) == targetOffset) {
                        out.add(Long.valueOf(pc));
                        break;
                    }
                } else if (regForm) {
                    out.add(Long.valueOf(pc));
                    break;
                }
            }
        }
        return out;
    }


    // MOVZ/MOVK immediate-materialization xrefs: pairs of wide-immediate
    // moves into the same register whose combined imm16 chunks equal the
    // target's runtime address (image base + file offset) or file offset.
    private List<Long> movImmXrefs(long targetOffset) throws Exception {
        List<Long> out = new ArrayList<Long>();
        long size = currentProgram.getMaxAddress().subtract(currentProgram.getMinAddress()) + 1;
        long base = currentProgram.getMinAddress().getOffset();
        long[] targets = {targetOffset, base + targetOffset};
        for (long pc = 0; pc + 4 <= size; pc += 4) {
            int w = wordAt(pc);
            int opc = (w >>> 29) & 0x3;
            if (opc != 2 && opc != 3) {
                continue; // MOVZ=2, MOVK=3 (wide immediate)
            }
            if (((w >>> 23) & 0x3f) == 0x25) {
                continue; // 32-bit forms handled by same imm field below
            }
            int rd = w & 0x1f;
            int hw = (w >>> 21) & 0x3;
            long chunk = (w >>> 5) & 0xffff;
            for (long t : targets) {
                if (((t >>> (16 * hw)) & 0xffff) != chunk) {
                    continue;
                }
                // look for the complementary chunk into same reg nearby
                for (int k = 1; k <= 4 && pc + 4l * k + 4 <= size; k++) {
                    int w2 = wordAt(pc + 4l * k);
                    int opc2 = (w2 >>> 29) & 0x3;
                    if (opc2 != 2 && opc2 != 3) {
                        continue;
                    }
                    if ((w2 & 0x1f) != rd) {
                        continue;
                    }
                    int hw2 = (w2 >>> 21) & 0x3;
                    long chunk2 = (w2 >>> 5) & 0xffff;
                    if (hw2 != hw && ((t >>> (16 * hw2)) & 0xffff) == chunk2) {
                        out.add(Long.valueOf(pc));
                        break;
                    }
                }
                if (!out.isEmpty() && out.get(out.size() - 1).longValue() == pc) {
                    break;
                }
            }
        }
        return out;
    }

    private Map<String, Object> anchorWindows() throws Exception {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        String[] needles = {
            "ANDROID!", "kernel size = 0x%x, ramdisk size = 0x%x",
            "loading boot image from %d..", "Invalid DT LENGTH!",
            "boot.img", "recovery.img", "Starting kernel at", "BOOTING TIME"
        };
        for (String needle : needles) {
            out.put(needle, anchorWindowFor(needle));
        }
        return out;
    }

    private Map<String, Object> anchorWindowFor(String needle) throws Exception {
        Map<String, Object> m = new LinkedHashMap<String, Object>();
        m.put("string", needle);
        Address strAddr = findAscii(needle);
        if (strAddr == null) {
            m.put("found", Boolean.FALSE);
            return m;
        }
        m.put("found", Boolean.TRUE);
        m.put("stringOffset", off(strAddr));
        long targetOff = strAddr.subtract(currentProgram.getMinAddress());
        List<Long> pcs = new ArrayList<Long>();
        ReferenceIterator it = currentProgram.getReferenceManager().getReferencesTo(strAddr);
        while (it.hasNext() && pcs.size() < 32) {
            long o = it.next().getFromAddress().subtract(currentProgram.getMinAddress());
            if (!pcs.contains(Long.valueOf(o))) {
                pcs.add(Long.valueOf(o));
            }
        }
        for (Long pc : adrpAddXrefs(targetOff)) {
            if (!pcs.contains(pc) && pcs.size() < 32) {
                pcs.add(pc);
            }
        }
        List<Map<String, Object>> sites = new ArrayList<Map<String, Object>>();
        Listing listing = currentProgram.getListing();
        Disassembler dis = Disassembler.getDisassembler(currentProgram, monitor, null);
        for (Long pcBox : pcs) {
            if (sites.size() >= 4) {
                break;
            }
            long pc = pcBox.longValue();
            Map<String, Object> site = new LinkedHashMap<String, Object>();
            site.put("pcOffset", String.format("0x%x", pc));
            Address pcAddr = currentProgram.getMinAddress().add(pc);
            Function fn = currentProgram.getFunctionManager().getFunctionContaining(pcAddr);
            if (fn != null) {
                site.put("containingFunction", fn.getName());
                site.put("containingEntryOffset", off(fn.getEntryPoint()));
                site.put("containingBodySize", Integer.valueOf((int) fn.getBody().getNumAddresses()));
                List<String> callees = new ArrayList<String>();
                InstructionIterator body = listing.getInstructions(fn.getBody(), true);
                while (body.hasNext() && callees.size() < 24) {
                    Instruction bi = body.next();
                    if (bi.getFlowType().isCall()) {
                        for (Reference r : bi.getReferencesFrom()) {
                            if (r.getReferenceType().isCall() && r.getToAddress() != null) {
                                String co = off(r.getToAddress());
                                if (!callees.contains(co)) {
                                    callees.add(co);
                                }
                            }
                        }
                    }
                }
                site.put("containingCallees", callees);
            }
            long startOff = Math.max(0, pc - 0x80);
            Address start = currentProgram.getMinAddress().add(startOff);
            dis.disassemble(start, null);
            List<Map<String, Object>> window = new ArrayList<Map<String, Object>>();
            InstructionIterator ii = listing.getInstructions(start, true);
            while (ii.hasNext() && window.size() < 140) {
                Instruction ins = ii.next();
                long o = ins.getAddress().subtract(currentProgram.getMinAddress());
                if (o > pc + 0x180) {
                    break;
                }
                Map<String, Object> im = instructionMap(ins);
                if (o == pc) {
                    im.put("isXrefPc", Boolean.TRUE);
                }
                window.add(im);
            }
            site.put("window", window);
            sites.add(site);
        }
        m.put("sites", sites);
        m.put("siteCountTotal", Integer.valueOf(pcs.size()));
        return m;
    }


    // Locate crypto routines by constants, since signature function names
    // do not resolve (runtime string pool, no symbols in BinaryLoader):
    // SHA-256 initial state H0/H1 and round constants K0/K1 as packed
    // little-endian words (compiler-emitted tables/immediates), plus the
    // SHA-1 round constant. Raw byte search over the program memory.
    private Map<String, Object> cryptoConstantSites() throws Exception {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        String[][] pats = {
            {"sha256_K0_0x428a2f98", "982f8a42"},
            {"sha256_K1_0x71374491", "91413771"},
            {"sha256_H0_0x6a09e667", "67e6096a"},
            {"sha256_H1_0xbb67ae85", "85ae67bb"},
            {"sha1_K0_0x5a827999", "9979825a"},
        };
        Memory mem = currentProgram.getMemory();
        for (String[] pat : pats) {
            List<String> hits = new ArrayList<String>();
            byte[] needle = new byte[4];
            for (int i = 0; i < 4; i++) {
                needle[i] = (byte) Integer.parseInt(pat[1].substring(i * 2, i * 2 + 2), 16);
            }
            Address addr = mem.getMinAddress();
            int guard = 0;
            while (addr != null && guard < 64) {
                Address found = mem.findBytes(addr, needle, null, true, monitor);
                if (found == null) {
                    break;
                }
                hits.add(off(found));
                addr = found.add(4);
                guard++;
            }
            out.put(pat[0], hits);
        }
        out.put("note", "packed LE constant sites; a K-table hit sequence "
                + "(K0,K1,...) marks a SHA-256 implementation, H0/H1 an "
                + "initial-state load; consumers must disassemble around hits");
        return out;
    }


    // For each packed crypto-constant hit, resolve the containing sweep
    // function (if any), its callers, and bounded windows at its entry
    // and around the constant site. This connects hash implementations
    // to the boot cluster without needing symbol resolution.
    private Map<String, Object> cryptoSiteFunctions() throws Exception {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        Map<String, Object> sites = cryptoConstantSites();
        Listing listing = currentProgram.getListing();
        for (Map.Entry<String, Object> e : sites.entrySet()) {
            if (!(e.getValue() instanceof List)) {
                continue;
            }
            @SuppressWarnings("unchecked")
            List<String> hits = (List<String>) e.getValue();
            List<Map<String, Object>> recs = new ArrayList<Map<String, Object>>();
            java.util.Set<String> seenFn = new java.util.HashSet<String>();
            for (String hit : hits) {
                long hitOff = Long.parseLong(hit.substring(2), 16);
                Address hitAddr = currentProgram.getMinAddress().add(hitOff);
                Function fn = currentProgram.getFunctionManager().getFunctionContaining(hitAddr);
                Map<String, Object> rec = new LinkedHashMap<String, Object>();
                rec.put("siteOffset", hit);
                if (fn == null) {
                    rec.put("containingFunction", null);
                    recs.add(rec);
                    continue;
                }
                String fnKey = off(fn.getEntryPoint());
                rec.put("containingFunction", fn.getName());
                rec.put("containingEntryOffset", fnKey);
                if (seenFn.contains(fnKey)) {
                    recs.add(rec);
                    continue;
                }
                seenFn.add(fnKey);
                rec.put("summary", functionSummary(fn));
                rec.put("callers", callSiteContext(fn));
                List<Map<String, Object>> head = new ArrayList<Map<String, Object>>();
                InstructionIterator ii = listing.getInstructions(fn.getBody(), true);
                while (ii.hasNext() && head.size() < 24) {
                    head.add(instructionMap(ii.next()));
                }
                rec.put("entryWindow", head);
                List<Map<String, Object>> around = new ArrayList<Map<String, Object>>();
                Instruction cur = listing.getInstructionAt(hitAddr);
                if (cur != null) {
                    Instruction c2 = cur;
                    for (int i = 0; i < 6 && c2 != null; i++) {
                        around.add(0, instructionMap(c2));
                        c2 = listing.getInstructionBefore(c2.getAddress());
                    }
                    c2 = listing.getInstructionAfter(cur.getAddress());
                    while (c2 != null && around.size() < 16) {
                        around.add(instructionMap(c2));
                        c2 = listing.getInstructionAfter(c2.getAddress());
                    }
                }
                rec.put("siteWindow", around);
                recs.add(rec);
            }
            out.put(e.getKey(), recs);
        }
        return out;
    }


    // ADRP+ADD references to crypto constant tables: resolves the SHA
    // update routines that consume K/H tables, their containing
    // functions and callers -- the call chain into any verification.
    private Map<String, Object> cryptoTableXrefs() throws Exception {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        String[][] tables = {
            {"sha256_K_table_0xe7ca8", "e7ca8"},
            {"sha256_H_0x17ea2c", "17ea2c"},
            {"sha256_H_0x1a22d4", "1a22d4"},
            {"sha256_H_0x1a2a00", "1a2a00"},
            {"sha256_H_0x1b3364", "1b3364"},
            {"sha1_K_0x180dfc", "180dfc"},
            {"sha1_K_0x1a1f60", "1a1f60"},
        };
        Listing listing = currentProgram.getListing();
        Disassembler dis = Disassembler.getDisassembler(currentProgram, monitor, null);
        for (String[] t : tables) {
            long targetOff = Long.parseLong(t[1], 16);
            Map<String, Object> rec = new LinkedHashMap<String, Object>();
            List<Long> pcs = adrpAddXrefs(targetOff);
            for (Long pc2 : adrpLoadXrefs(targetOff)) {
                if (!pcs.contains(pc2)) {
                    pcs.add(pc2);
                }
            }
            for (Long pc2 : movImmXrefs(targetOff)) {
                if (!pcs.contains(pc2)) {
                    pcs.add(pc2);
                }
            }
            rec.put("tableOffset", "0x" + t[1]);
            rec.put("xrefCount", Integer.valueOf(pcs.size()));
            List<Map<String, Object>> sites = new ArrayList<Map<String, Object>>();
            for (Long pcBox : pcs) {
                if (sites.size() >= 6) {
                    break;
                }
                long pc = pcBox.longValue();
                Map<String, Object> site = new LinkedHashMap<String, Object>();
                site.put("pcOffset", String.format("0x%x", pc));
                Address pcAddr = currentProgram.getMinAddress().add(pc);
                Function fn = currentProgram.getFunctionManager().getFunctionContaining(pcAddr);
                if (fn != null) {
                    site.put("containingFunction", fn.getName());
                    site.put("containingEntryOffset", off(fn.getEntryPoint()));
                    site.put("containingBodySize", Integer.valueOf((int) fn.getBody().getNumAddresses()));
                    List<Map<String, Object>> callers = new ArrayList<Map<String, Object>>();
                    ReferenceIterator refs = currentProgram.getReferenceManager().getReferencesTo(fn.getEntryPoint());
                    while (refs.hasNext() && callers.size() < 12) {
                        Reference r = refs.next();
                        if (r.getReferenceType().isCall() || r.getReferenceType().isJump()) {
                            Map<String, Object> c = new LinkedHashMap<String, Object>();
                            c.put("fromOffset", off(r.getFromAddress()));
                            Function cf = currentProgram.getFunctionManager().getFunctionContaining(r.getFromAddress());
                            if (cf != null) {
                                c.put("caller", cf.getName());
                                c.put("callerEntryOffset", off(cf.getEntryPoint()));
                            }
                            callers.add(c);
                        }
                    }
                    site.put("callers", callers);
                }
                long startOff = Math.max(0, pc - 0x40);
                Address start = currentProgram.getMinAddress().add(startOff);
                dis.disassemble(start, null);
                List<Map<String, Object>> window = new ArrayList<Map<String, Object>>();
                InstructionIterator ii = listing.getInstructions(start, true);
                while (ii.hasNext() && window.size() < 48) {
                    Instruction ins = ii.next();
                    long o = ins.getAddress().subtract(currentProgram.getMinAddress());
                    if (o > pc + 0x80) {
                        break;
                    }
                    window.add(instructionMap(ins));
                }
                site.put("window", window);
                sites.add(site);
            }
            rec.put("sites", sites);
            out.put(t[0], rec);
        }
        return out;
    }

    // Deep evidence for the handoff function and its exclusive callees:
    // summary, callees, callers, indirect-branch sites (kernel-transfer
    // candidates) with surrounding register-setup windows.
    private Map<String, Object> handoffCalleesDeep() throws Exception {
        List<Map<String, Object>> outList = new ArrayList<Map<String, Object>>();
        long[] entries = {0x7e800L, 0x63ac0L, 0x63b00L, 0x63c3cL, 0xa8840L, 0x98834L, 0x766d4L, 0xa25a8L, 0xa25b4L, 0xa0288L, 0xa0294L, 0x65ad4L, 0x66084L, 0x6644cL, 0x664b4L, 0x65f10L, 0x6d6e0L, 0xa3b10L, 0x86a2cL, 0x9e680L, 0x9f3f4L, 0xb4d6cL, 0xb2af0L, 0x6654cL, 0xa18e4L, 0x66da0L, 0x677b4L, 0xa1524L, 0x9ffa4L, 0xa1d30L, 0x9fc18L, 0xb08bcL, 0xaee44L, 0x6c8a0L, 0x6da54L, 0x6e0c8L, 0x6e1c0L, 0xae778L, 0xae4dcL, 0xae5c8L, 0xaf9f0L, 0x750f0L, 0x751c0L, 0x752c8L, 0x74660L, 0xa3c40L, 0xb1ed4L, 0x9dbf4L, 0x9dcbcL, 0x9dbc8L, 0x9dca4L, 0x9dbdcL, 0xaeb38L, 0xaecd0L};
        Listing listing = currentProgram.getListing();
        for (long e : entries) {
            Map<String, Object> rec = new LinkedHashMap<String, Object>();
            rec.put("requestedEntryOffset", String.format("0x%x", e));
            Address addr = currentProgram.getMinAddress().add(e);
            Function fn = currentProgram.getFunctionManager().getFunctionAt(addr);
            if (fn == null) {
                fn = currentProgram.getFunctionManager().getFunctionContaining(addr);
                rec.put("resolvedVia", "containing");
            } else {
                rec.put("resolvedVia", "entry");
            }
            if (fn == null) {
                rec.put("found", Boolean.FALSE);
                outList.add(rec);
                continue;
            }
            rec.put("found", Boolean.TRUE);
            rec.put("summary", functionSummary(fn));
            List<String> callees = new ArrayList<String>();
            List<Map<String, Object>> indirect = new ArrayList<Map<String, Object>>();
            List<String> insns = new ArrayList<String>();
            InstructionIterator ii = listing.getInstructions(fn.getBody(), true);
            while (ii.hasNext()) {
                Instruction ins = ii.next();
                if (insns.size() < 64) {
                    insns.add(off(ins.getAddress()) + ": " + ins.toString());
                }
                if (ins.getFlowType().isCall()) {
                    for (Reference r : ins.getReferencesFrom()) {
                        if (r.getReferenceType().isCall() && r.getToAddress() != null) {
                            String co = off(r.getToAddress());
                            if (!callees.contains(co)) {
                                callees.add(co);
                            }
                        }
                    }
                }
                String mnem = ins.getMnemonicString().toLowerCase();
                if (mnem.equals("blr") || mnem.equals("br") || mnem.equals("eret")
                        || mnem.equals("smc") || mnem.equals("svc")) {
                    Map<String, Object> ib = new LinkedHashMap<String, Object>();
                    ib.put("offset", off(ins.getAddress()));
                    ib.put("instruction", ins.toString());
                    List<Map<String, Object>> before = new ArrayList<Map<String, Object>>();
                    Instruction cur = listing.getInstructionBefore(ins.getAddress());
                    while (cur != null && before.size() < 10) {
                        before.add(0, instructionMap(cur));
                        cur = listing.getInstructionBefore(cur.getAddress());
                    }
                    ib.put("before", before);
                    List<Map<String, Object>> after = new ArrayList<Map<String, Object>>();
                    cur = listing.getInstructionAfter(ins.getAddress());
                    while (cur != null && after.size() < 6) {
                        after.add(instructionMap(cur));
                        cur = listing.getInstructionAfter(cur.getAddress());
                    }
                    ib.put("after", after);
                    // Provenance: prior writes to the branch target register
                    // (string-level dest match on the mnemonic operand 1).
                    List<String> prov = new ArrayList<String>();
                    String tgtReg = null;
                    String[] parts = ins.toString().trim().split("\s+");
                    if (parts.length > 1) {
                        tgtReg = parts[1].split(",")[0].trim();
                    }
                    if (tgtReg != null) {
                        InstructionIterator pit = listing.getInstructions(fn.getBody(), true);
                        while (pit.hasNext()) {
                            Instruction pi2 = pit.next();
                            if (pi2.getAddress().compareTo(ins.getAddress()) >= 0) {
                                break;
                            }
                            String t2 = pi2.toString();
                            String[] p2 = t2.trim().split("\s+");
                            if (p2.length > 1 && p2[1].startsWith(tgtReg + ",")) {
                                prov.add(off(pi2.getAddress()) + ": " + t2);
                            }
                        }
                    }
                    ib.put("targetRegister", tgtReg);
                    ib.put("targetProvenance", prov);
                    if (indirect.size() < 32) {
                        indirect.add(ib);
                    }
                }
            }
            rec.put("callees", callees);
            rec.put("indirectBranches", indirect);
            rec.put("firstInstructions", insns);
            rec.put("callSiteContext", callSiteContext(fn));
            outList.add(rec);
        }
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        out.put("functions", outList);
        out.put("note", "sweep-function boundaries; indirect sites are transfer "
                + "candidates -- register provenance must be read from before-windows");
        return out;
    }


    // GOT-indirection resolution for crypto tables: find u64 slots holding
    // each table's runtime address (minAddress + file offset) or raw file
    // offset, then ADRP+LDR/ADD references to those slots with containing
    // functions/callers/windows. Zero across all forms is reported as-is.
    private Map<String, Object> gotSlotXrefs() throws Exception {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        String[][] tables = {
            {"sha256_K_0xe7ca8", "e7ca8"}, {"sha256_H_0x17ea2c", "17ea2c"},
            {"sha256_H_0x1a22d4", "1a22d4"}, {"sha256_H_0x1a2a00", "1a2a00"},
            {"sha256_H_0x1b3364", "1b3364"}, {"sha1_K_0x180dfc", "180dfc"},
            {"sha1_K_0x1a1f60", "1a1f60"},
        };
        Memory mem = currentProgram.getMemory();
        long baseOff = currentProgram.getMinAddress().getOffset();
        Listing listing = currentProgram.getListing();
        Disassembler dis = Disassembler.getDisassembler(currentProgram, monitor, null);
        for (String[] t : tables) {
            long tableOff = Long.parseLong(t[1], 16);
            Map<String, Object> rec = new LinkedHashMap<String, Object>();
            List<Long> slotOffs = new ArrayList<Long>();
            for (long val : new long[]{baseOff + tableOff, tableOff}) {
                byte[] needle = new byte[8];
                for (int i = 0; i < 8; i++) {
                    needle[i] = (byte) ((val >>> (8 * i)) & 0xff);
                }
                Address a = mem.getMinAddress();
                int guard = 0;
                while (a != null && guard < 32) {
                    Address found = mem.findBytes(a, needle, null, true, monitor);
                    if (found == null) {
                        break;
                    }
                    long so = found.subtract(currentProgram.getMinAddress());
                    if (!slotOffs.contains(Long.valueOf(so))) {
                        slotOffs.add(Long.valueOf(so));
                    }
                    a = found.add(8);
                    guard++;
                }
            }
            List<String> slotStrs = new ArrayList<String>();
            for (Long so : slotOffs) {
                slotStrs.add(String.format("0x%x", so.longValue()));
            }
            rec.put("gotSlots", slotStrs);
            List<Map<String, Object>> sites = new ArrayList<Map<String, Object>>();
            for (Long slotBox : slotOffs) {
                long slotOff = slotBox.longValue();
                List<Long> pcs = adrpAddXrefs(slotOff);
                for (Long pc2 : adrpLoadXrefs(slotOff)) {
                    if (!pcs.contains(pc2)) {
                        pcs.add(pc2);
                    }
                }
                for (Long pcBox : pcs) {
                    if (sites.size() >= 6) {
                        break;
                    }
                    long pc = pcBox.longValue();
                    Map<String, Object> site = new LinkedHashMap<String, Object>();
                    site.put("slotOffset", String.format("0x%x", slotOff));
                    site.put("pcOffset", String.format("0x%x", pc));
                    Address pcAddr = currentProgram.getMinAddress().add(pc);
                    Function fn = currentProgram.getFunctionManager().getFunctionContaining(pcAddr);
                    if (fn != null) {
                        site.put("containingFunction", fn.getName());
                        site.put("containingEntryOffset", off(fn.getEntryPoint()));
                        List<Map<String, Object>> callers = new ArrayList<Map<String, Object>>();
                        ReferenceIterator refs = currentProgram.getReferenceManager().getReferencesTo(fn.getEntryPoint());
                        while (refs.hasNext() && callers.size() < 12) {
                            Reference r = refs.next();
                            if (r.getReferenceType().isCall() || r.getReferenceType().isJump()) {
                                Map<String, Object> c = new LinkedHashMap<String, Object>();
                                c.put("fromOffset", off(r.getFromAddress()));
                                Function cf = currentProgram.getFunctionManager().getFunctionContaining(r.getFromAddress());
                                if (cf != null) {
                                    c.put("callerEntryOffset", off(cf.getEntryPoint()));
                                }
                                callers.add(c);
                            }
                        }
                        site.put("callers", callers);
                    }
                    long startOff = Math.max(0, pc - 0x40);
                    Address start = currentProgram.getMinAddress().add(startOff);
                    dis.disassemble(start, null);
                    List<Map<String, Object>> window = new ArrayList<Map<String, Object>>();
                    InstructionIterator ii = listing.getInstructions(start, true);
                    while (ii.hasNext() && window.size() < 48) {
                        Instruction ins = ii.next();
                        long o = ins.getAddress().subtract(currentProgram.getMinAddress());
                        if (o > pc + 0x80) {
                            break;
                        }
                        window.add(instructionMap(ins));
                    }
                    site.put("window", window);
                    sites.add(site);
                }
            }
            rec.put("sites", sites);
            rec.put("slotCount", Integer.valueOf(slotOffs.size()));
            out.put(t[0], rec);
        }
        out.put("note", "u64 slot search over program memory for runtime (base+off) "
                + "and raw file-offset table addresses; xrefs via ADD+LDR scans");
        return out;
    }


    // All ADRP sites targeting a given file-offset page (any following
    // addressing form), with containing function/callers/window. This
    // widens the net beyond ADD/LDR/MOVIMM exact forms: if a table page
    // is never ADRP-targeted at all, it is not directly addressed.
    private List<Long> adrpPageSites(long targetPageOff) throws Exception {
        List<Long> out = new ArrayList<Long>();
        long size = currentProgram.getMaxAddress().subtract(currentProgram.getMinAddress()) + 1;
        for (long pc = 0; pc + 4 <= size; pc += 4) {
            int w = wordAt(pc);
            if ((w & 0x9f000000) != 0x90000000) {
                continue;
            }
            long imm = (((long) ((w >>> 5) & 0x7ffff)) << 2) | ((w >>> 29) & 0x3);
            if ((imm & (1l << 20)) != 0) {
                imm -= (1l << 21);
            }
            long page = (pc & ~0xfffl) + imm * 4096l;
            if (page == targetPageOff) {
                out.add(Long.valueOf(pc));
            }
        }
        return out;
    }

    private Map<String, Object> pageSitesFor(String label, long pageOff, int maxSites) throws Exception {
        Map<String, Object> rec = new LinkedHashMap<String, Object>();
        rec.put("pageOffset", String.format("0x%x", pageOff));
        List<Long> pcs = adrpPageSites(pageOff);
        rec.put("adrpSiteCount", Integer.valueOf(pcs.size()));
        Listing listing = currentProgram.getListing();
        Disassembler dis = Disassembler.getDisassembler(currentProgram, monitor, null);
        List<Map<String, Object>> sites = new ArrayList<Map<String, Object>>();
        for (Long pcBox : pcs) {
            if (sites.size() >= maxSites) {
                break;
            }
            long pc = pcBox.longValue();
            Map<String, Object> site = new LinkedHashMap<String, Object>();
            site.put("pcOffset", String.format("0x%x", pc));
            Address pcAddr = currentProgram.getMinAddress().add(pc);
            Function fn = currentProgram.getFunctionManager().getFunctionContaining(pcAddr);
            if (fn != null) {
                site.put("containingFunction", fn.getName());
                site.put("containingEntryOffset", off(fn.getEntryPoint()));
                List<String> callers = new ArrayList<String>();
                ReferenceIterator refs = currentProgram.getReferenceManager().getReferencesTo(fn.getEntryPoint());
                while (refs.hasNext() && callers.size() < 8) {
                    Reference r = refs.next();
                    if (r.getReferenceType().isCall() || r.getReferenceType().isJump()) {
                        Function cf = currentProgram.getFunctionManager().getFunctionContaining(r.getFromAddress());
                        callers.add(cf == null ? off(r.getFromAddress()) : off(cf.getEntryPoint()));
                    }
                }
                site.put("containingCallers", callers);
            }
            long startOff = Math.max(0, pc - 0x20);
            Address start = currentProgram.getMinAddress().add(startOff);
            dis.disassemble(start, null);
            List<Map<String, Object>> window = new ArrayList<Map<String, Object>>();
            InstructionIterator ii = listing.getInstructions(start, true);
            while (ii.hasNext() && window.size() < 24) {
                Instruction ins = ii.next();
                long o = ins.getAddress().subtract(currentProgram.getMinAddress());
                if (o > pc + 0x50) {
                    break;
                }
                window.add(instructionMap(ins));
            }
            site.put("window", window);
            sites.add(site);
        }
        rec.put("sites", sites);
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        out.put(label, rec);
        return out;
    }

    private Map<String, Object> tablePageSites() throws Exception {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        String[][] tables = {
            {"sha256_K_page_0xe7000", "e7000"}, {"sha256_H_page_0x17e000", "17e000"},
            {"sha256_H_page_0x1a2000", "1a2000"}, {"sha256_H_page_0x1b3000", "1b3000"},
            {"sha1_K_page_0x180000", "180000"}, {"sha1_K_page_0x1a1000", "1a1000"},
        };
        for (String[] t : tables) {
            out.putAll(pageSitesFor(t[0], Long.parseLong(t[1], 16), 6));
        }
        return out;
    }

    private Map<String, Object> gotPageSites() throws Exception {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        // Runtime GOT pages observed in provenance windows: 0x2130000,
        // 0x2131000, 0x2132000 -> file offsets (base 0x2000000):
        String[][] pages = {
            {"got_page_0x2130000", "130000"}, {"got_page_0x2131000", "131000"},
            {"got_page_0x2132000", "132000"},
        };
        Memory mem = currentProgram.getMemory();
        long baseOff = currentProgram.getMinAddress().getOffset();
        long progSize = currentProgram.getMaxAddress().subtract(currentProgram.getMinAddress()) + 1;
        for (String[] pg : pages) {
            long pageOff = Long.parseLong(pg[1], 16);
            @SuppressWarnings("unchecked")
            Map<String, Object> rec = (Map<String, Object>) pageSitesFor(pg[0], pageOff, 4).get(pg[0]);
            // GOT slot values in this page that point into the program.
            List<String> ptrSlots = new ArrayList<String>();
            byte[] buf = new byte[8];
            for (long so = pageOff; so < pageOff + 0x1000 && ptrSlots.size() < 24; so += 8) {
                mem.getBytes(currentProgram.getMinAddress().add(so), buf, 0, 8);
                long v = 0;
                for (int i = 7; i >= 0; i--) {
                    v = (v << 8) | (buf[i] & 0xffL);
                }
                if (v >= baseOff && v < baseOff + progSize) {
                    ptrSlots.add(String.format("0x%x->0x%x", so, v - baseOff));
                }
            }
            rec.put("inProgramPointerSlotsFirstPage", ptrSlots);
            out.put(pg[0], rec);
        }
        return out;
    }


    // Relative-GOT reconstruction: scan GOT-region slots (file offsets
    // 0x130000..0x140000, runtime pages 0x2130000+) and record, per slot,
    // the raw u64 value plus each interpretation: absolute runtime
    // pointer, program-relative offset, and slot-relative delta to each
    // SHA table. Slots matching a crypto table under ANY interpretation
    // get xref sites (containing function/callers/window). No guessed
    // offsets: interpretations are labelled, raw values preserved.
    private Map<String, Object> gotRelativeReconstruction() throws Exception {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        Memory mem = currentProgram.getMemory();
        long baseOff = currentProgram.getMinAddress().getOffset();
        long progSize = currentProgram.getMaxAddress().subtract(currentProgram.getMinAddress()) + 1;
        long[] tables = {0xe7ca8L, 0x17ea2cL, 0x1a22d4L, 0x1a2a00L, 0x1b3364L, 0x180dfcL, 0x1a1f60L};
        List<Map<String, Object>> records = new ArrayList<Map<String, Object>>();
        Listing listing = currentProgram.getListing();
        Disassembler dis = Disassembler.getDisassembler(currentProgram, monitor, null);
        byte[] buf = new byte[8];
        int nonzero = 0;
        for (long so = 0x130000L; so < 0x140000L; so += 8) {
            mem.getBytes(currentProgram.getMinAddress().add(so), buf, 0, 8);
            long v = 0;
            for (int i = 7; i >= 0; i--) {
                v = (v << 8) | (buf[i] & 0xffL);
            }
            if (v == 0) {
                continue;
            }
            nonzero++;
            Map<String, Object> rec = new LinkedHashMap<String, Object>();
            rec.put("slotOffset", String.format("0x%x", so));
            rec.put("rawValue", String.format("0x%x", v));
            boolean interesting = false;
            if (v >= baseOff && v < baseOff + progSize) {
                rec.put("absTargetOffset", String.format("0x%x", v - baseOff));
                interesting = true;
            }
            if (v >= 0 && v < progSize) {
                rec.put("sizeRelativeTargetOffset", String.format("0x%x", v));
            }
            for (long t : tables) {
                long slotRuntime = baseOff + so;
                long tableRuntime = baseOff + t;
                if (v == tableRuntime - slotRuntime) {
                    rec.put("slotRelativeTable", String.format("0x%x", t));
                    interesting = true;
                }
                if (v == t) {
                    rec.put("rawEqualsTableOffset", String.format("0x%x", t));
                    interesting = true;
                }
            }
            if (!interesting && records.size() >= 40) {
                continue;
            }
            if (interesting) {
                List<Long> pcs = adrpAddXrefs(so);
                for (Long pc2 : adrpLoadXrefs(so)) {
                    if (!pcs.contains(pc2)) {
                        pcs.add(pc2);
                    }
                }
                List<String> sites = new ArrayList<String>();
                for (Long pcBox : pcs) {
                    if (sites.size() >= 6) {
                        break;
                    }
                    sites.add(String.format("0x%x", pcBox.longValue()));
                }
                rec.put("xrefPcs", sites);
                rec.put("xrefCount", Integer.valueOf(pcs.size()));
                if (!pcs.isEmpty()) {
                    long pc = pcs.get(0).longValue();
                    Address pcAddr = currentProgram.getMinAddress().add(pc);
                    Function fn = currentProgram.getFunctionManager().getFunctionContaining(pcAddr);
                    if (fn != null) {
                        rec.put("firstSiteContainingEntryOffset", off(fn.getEntryPoint()));
                    }
                    long startOff = Math.max(0, pc - 0x20);
                    Address start = currentProgram.getMinAddress().add(startOff);
                    dis.disassemble(start, null);
                    List<Map<String, Object>> window = new ArrayList<Map<String, Object>>();
                    InstructionIterator ii = listing.getInstructions(start, true);
                    while (ii.hasNext() && window.size() < 24) {
                        Instruction ins = ii.next();
                        if (ins.getAddress().subtract(currentProgram.getMinAddress()) > pc + 0x50) {
                            break;
                        }
                        window.add(instructionMap(ins));
                    }
                    rec.put("firstSiteWindow", window);
                }
                records.add(rec);
            }
        }
        out.put("nonzeroSlotsScanned", Integer.valueOf(nonzero));
        out.put("records", records);
        out.put("note", "interpretations labelled per slot; raw values preserved; "
                + "a slot-relative/raw match alone does not prove a consumer exists");
        return out;
    }


    // Pointer-table discovery for caller-less dispatch functions: search
    // program memory for u64/u32 slots holding the target's runtime
    // address (minAddress+offset) or raw file offset. For each hit slot,
    // dump neighbouring slots classified by interpretation and resolve
    // xref sites (containing function = table consumer/dispatcher).
    private Map<String, Object> pointerTableScan() throws Exception {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        long baseOff = currentProgram.getMinAddress().getOffset();
        long progSize = currentProgram.getMaxAddress().subtract(currentProgram.getMinAddress()) + 1;
        Memory mem = currentProgram.getMemory();
        Listing listing = currentProgram.getListing();
        Disassembler dis = Disassembler.getDisassembler(currentProgram, monitor, null);
        long[][] targets = {{0x6654cL}, {0x66da0L}};
        String[] names = {"FUN_0206654c", "FUN_02066da0"};
        for (int ti = 0; ti < targets.length; ti++) {
            long tOff = targets[ti][0];
            Map<String, Object> rec = new LinkedHashMap<String, Object>();
            rec.put("targetName", names[ti]);
            rec.put("targetOffset", String.format("0x%x", tOff));
            List<Long> slotOffs = new ArrayList<Long>();
            for (long val : new long[]{baseOff + tOff, tOff}) {
                for (int width : new int[]{8, 4}) {
                    byte[] needle = new byte[width];
                    for (int i = 0; i < width; i++) {
                        needle[i] = (byte) ((val >>> (8 * i)) & 0xff);
                    }
                    Address a = mem.getMinAddress();
                    int guard = 0;
                    while (a != null && guard < 32) {
                        Address found = mem.findBytes(a, needle, null, true, monitor);
                        if (found == null) {
                            break;
                        }
                        long so = found.subtract(currentProgram.getMinAddress());
                        if ((width == 8 && (so & 7) == 0) || width == 4) {
                            if (!slotOffs.contains(Long.valueOf(so))) {
                                slotOffs.add(Long.valueOf(so));
                            }
                        }
                        a = found.add(width);
                        guard++;
                    }
                }
            }
            rec.put("slotOffsets", slotOffs.stream().map(x -> String.format("0x%x", x.longValue())).collect(java.util.stream.Collectors.toList()));
            List<Map<String, Object>> hits = new ArrayList<Map<String, Object>>();
            byte[] buf8 = new byte[8];
            for (Long slotBox : slotOffs) {
                long slotOff = slotBox.longValue();
                Map<String, Object> hit = new LinkedHashMap<String, Object>();
                hit.put("slotOffset", String.format("0x%x", slotOff));
                List<String> neigh = new ArrayList<String>();
                for (long no = slotOff - 80; no <= slotOff + 80; no += 8) {
                    if (no < 0 || no + 8 > progSize) {
                        continue;
                    }
                    mem.getBytes(currentProgram.getMinAddress().add(no), buf8, 0, 8);
                    long v = 0;
                    for (int i = 7; i >= 0; i--) {
                        v = (v << 8) | (buf8[i] & 0xffL);
                    }
                    String cls;
                    if (v == baseOff + tOff || v == tOff) {
                        cls = "TARGET";
                    } else if (v >= baseOff && v < baseOff + progSize) {
                        cls = "fn->0x" + Long.toHexString(v - baseOff);
                    } else if (v == 0) {
                        cls = "zero";
                    } else if (v >= 0 && v < 0x100000L) {
                        cls = "small";
                    } else {
                        cls = "other";
                    }
                    neigh.add(String.format("0x%x=%x(%s)", no, v, cls));
                }
                hit.put("neighbors", neigh);
                List<Long> pcs = adrpAddXrefs(slotOff);
                for (Long pc2 : adrpLoadXrefs(slotOff)) {
                    if (!pcs.contains(pc2)) {
                        pcs.add(pc2);
                    }
                }
                hit.put("xrefCount", Integer.valueOf(pcs.size()));
                List<Map<String, Object>> sites = new ArrayList<Map<String, Object>>();
                for (Long pcBox : pcs) {
                    if (sites.size() >= 4) {
                        break;
                    }
                    long pc = pcBox.longValue();
                    Map<String, Object> site = new LinkedHashMap<String, Object>();
                    site.put("pcOffset", String.format("0x%x", pc));
                    Address pcAddr = currentProgram.getMinAddress().add(pc);
                    Function fn = currentProgram.getFunctionManager().getFunctionContaining(pcAddr);
                    if (fn != null) {
                        site.put("containingFunction", fn.getName());
                        site.put("containingEntryOffset", off(fn.getEntryPoint()));
                    }
                    long startOff = Math.max(0, pc - 0x20);
                    Address start = currentProgram.getMinAddress().add(startOff);
                    dis.disassemble(start, null);
                    List<Map<String, Object>> window = new ArrayList<Map<String, Object>>();
                    InstructionIterator ii = listing.getInstructions(start, true);
                    while (ii.hasNext() && window.size() < 24) {
                        Instruction ins = ii.next();
                        if (ins.getAddress().subtract(currentProgram.getMinAddress()) > pc + 0x50) {
                            break;
                        }
                        window.add(instructionMap(ins));
                    }
                    site.put("window", window);
                    sites.add(site);
                }
                hit.put("sites", sites);
                hits.add(hit);
            }
            rec.put("hits", hits);
            out.put(names[ti], rec);
        }
        out.put("note", "slot = file offset of pointer-sized entry; neighbors classified "
                + "TARGET / fn->fileOffset / zero / small / other; xref sites resolve table consumer");
        return out;
    }


    // Computed-address references to a function entry: merge ADD, LDR and
    // MOVIMM scans targeting the function's file offset (and runtime
    // address). Sites resolve the containing function + window; this is
    // how a caller-less (sweep) function can still be entered.
    private Map<String, Object> entryRefScan() throws Exception {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        long baseOff = currentProgram.getMinAddress().getOffset();
        long[] targets = {0x6654cL, 0x66da0L, 0x9fc18L};
        String[] names = {"FUN_0206654c", "FUN_02066da0", "FUN_0209fc18"};
        Listing listing = currentProgram.getListing();
        Disassembler dis = Disassembler.getDisassembler(currentProgram, monitor, null);
        for (int ti = 0; ti < targets.length; ti++) {
            long tOff = targets[ti];
            Map<String, Object> rec = new LinkedHashMap<String, Object>();
            rec.put("targetName", names[ti]);
            rec.put("targetOffset", String.format("0x%x", tOff));
            List<Long> pcs = new ArrayList<Long>();
            for (Long pc : adrpAddXrefs(tOff)) {
                if (!pcs.contains(pc)) pcs.add(pc);
            }
            for (Long pc : adrpLoadXrefs(tOff)) {
                if (!pcs.contains(pc)) pcs.add(pc);
            }
            for (Long pc : movImmXrefs(tOff)) {
                if (!pcs.contains(pc)) pcs.add(pc);
            }
            // also: reference-manager refs to the entry point
            try {
                ReferenceIterator refs = currentProgram.getReferenceManager()
                        .getReferencesTo(currentProgram.getMinAddress().add(tOff));
                while (refs.hasNext()) {
                    long o = refs.next().getFromAddress().subtract(currentProgram.getMinAddress());
                    if (!pcs.contains(Long.valueOf(o))) {
                        pcs.add(Long.valueOf(o));
                    }
                }
            } catch (Exception ignored) {
            }
            rec.put("xrefCount", Integer.valueOf(pcs.size()));
            List<Map<String, Object>> sites = new ArrayList<Map<String, Object>>();
            for (Long pcBox : pcs) {
                if (sites.size() >= 6) {
                    break;
                }
                long pc = pcBox.longValue();
                Map<String, Object> site = new LinkedHashMap<String, Object>();
                site.put("pcOffset", String.format("0x%x", pc));
                Address pcAddr = currentProgram.getMinAddress().add(pc);
                Function fn = currentProgram.getFunctionManager().getFunctionContaining(pcAddr);
                if (fn != null) {
                    site.put("containingFunction", fn.getName());
                    site.put("containingEntryOffset", off(fn.getEntryPoint()));
                }
                long startOff = Math.max(0, pc - 0x20);
                Address start = currentProgram.getMinAddress().add(startOff);
                dis.disassemble(start, null);
                List<Map<String, Object>> window = new ArrayList<Map<String, Object>>();
                InstructionIterator ii = listing.getInstructions(start, true);
                while (ii.hasNext() && window.size() < 24) {
                    Instruction ins = ii.next();
                    if (ins.getAddress().subtract(currentProgram.getMinAddress()) > pc + 0x50) {
                        break;
                    }
                    window.add(instructionMap(ins));
                }
                site.put("window", window);
                sites.add(site);
            }
            rec.put("sites", sites);
            // preceding bytes window (fallthrough check)
            long preOff = Math.max(0, tOff - 0x40);
            Address pre = currentProgram.getMinAddress().add(preOff);
            dis.disassemble(pre, null);
            List<Map<String, Object>> preWin = new ArrayList<Map<String, Object>>();
            InstructionIterator pii = listing.getInstructions(pre, true);
            while (pii.hasNext() && preWin.size() < 20) {
                Instruction ins = pii.next();
                if (ins.getAddress().subtract(currentProgram.getMinAddress()) > tOff + 0x10) {
                    break;
                }
                preWin.add(instructionMap(ins));
            }
            rec.put("precedingWindow", preWin);
            out.put(names[ti], rec);
        }
        return out;
    }


    // Slot-relative dispatch scan: every byte offset, u32/u64 signed
    // values, testing value == targetRuntime - slotRuntime and the
    // reverse delta, for FUN_0206654c / FUN_02066da0. Hits are validated
    // by resolving adjacent slots under the same interpretation and
    // checking targets land at known sweep-function entries.
    private Map<String, Object> slotRelativeScan() throws Exception {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        Memory mem = currentProgram.getMemory();
        long baseOff = currentProgram.getMinAddress().getOffset();
        long progSize = currentProgram.getMaxAddress().subtract(currentProgram.getMinAddress()) + 1;
        // Load the whole image once (bounded, ~2 MiB) for the byte scan.
        byte[] img = new byte[(int) progSize];
        int got = 0;
        Address cursor = currentProgram.getMinAddress();
        while (got < img.length) {
            int want = Math.min(65536, img.length - got);
            int r = mem.getBytes(cursor, img, got, want);
            if (r <= 0) {
                break;
            }
            got += r;
            cursor = cursor.add(r);
        }
        long[][] targs = {{0x6654cL}, {0x66da0L}};
        String[] names = {"FUN_0206654c", "FUN_02066da0"};
        ghidra.program.model.listing.FunctionManager fm = currentProgram.getFunctionManager();
        for (int ti = 0; ti < targs.length; ti++) {
            long tOff = targs[ti][0];
            long tRun = baseOff + tOff;
            Map<String, Object> rec = new LinkedHashMap<String, Object>();
            rec.put("targetName", names[ti]);
            rec.put("targetOffset", String.format("0x%x", tOff));
            rec.put("targetRuntime", String.format("0x%x", tRun));
            rec.put("coverageBytes", Integer.valueOf(got));
            List<Map<String, Object>> hits = new ArrayList<Map<String, Object>>();
            for (int width : new int[]{8, 4}) {
                for (long so = 0; so + width <= got; so++) {
                    long v = 0;
                    for (int i = width - 1; i >= 0; i--) {
                        v = (v << 8) | (img[(int) so + i] & 0xffL);
                    }
                    long sv = (width == 4) ? (int) v : v;
                    long slotRun = baseOff + so;
                    String form = null;
                    if (sv == tRun - slotRun) {
                        form = "target-minus-slot";
                    } else if (sv == slotRun - tRun) {
                        form = "slot-minus-target";
                    }
                    if (form == null) {
                        continue;
                    }
                    Map<String, Object> hit = new LinkedHashMap<String, Object>();
                    hit.put("slotOffset", String.format("0x%x", so));
                    hit.put("width", Integer.valueOf(width));
                    hit.put("alignment", Integer.valueOf((int) (so % 8)));
                    hit.put("form", form);
                    hit.put("rawValue", String.format("0x%x", v));
                    // Validate neighbours under the same form.
                    List<String> neigh = new ArrayList<String>();
                    int validFn = 0;
                    for (long no = so - 4 * width; no <= so + 4 * width; no += width) {
                        if (no < 0 || no + width > got) {
                            continue;
                        }
                        long nv = 0;
                        for (int i = width - 1; i >= 0; i--) {
                            nv = (nv << 8) | (img[(int) no + i] & 0xffL);
                        }
                        long snv = (width == 4) ? (int) nv : nv;
                        long resolvedRun = form.equals("target-minus-slot")
                                ? (baseOff + no) + snv : no;
                        // resolved runtime for slot-minus-target form is
                        // not a pointer; mark neighbours unclassified there.
                        String cls = "other";
                        if (form.equals("target-minus-slot")) {
                            if (resolvedRun == tRun) {
                                cls = "TARGET";
                            } else if (resolvedRun >= baseOff && resolvedRun < baseOff + progSize) {
                                long ro = resolvedRun - baseOff;
                                boolean isFn = fm.getFunctionAt(currentProgram.getMinAddress().add(ro)) != null;
                                cls = isFn ? "fn->0x" + Long.toHexString(ro) : "inprog->0x" + Long.toHexString(ro);
                                if (isFn) {
                                    validFn++;
                                }
                            }
                        }
                        neigh.add(String.format("0x%x=%x(%s)", no, nv, cls));
                    }
                    hit.put("neighbors", neigh);
                    hit.put("neighborFunctionEntries", Integer.valueOf(validFn));
                    hits.add(hit);
                    if (hits.size() >= 24) {
                        break;
                    }
                }
                if (hits.size() >= 24) {
                    break;
                }
            }
            rec.put("hits", hits);
            rec.put("hitCount", Integer.valueOf(hits.size()));
            out.put(names[ti], rec);
        }
        out.put("note", "byte-offset scan (alignment 0..7) of signed u32/u64 slots; "
                + "forms tested: value==target-slot and value==slot-target "
                + "(runtime base = program min address); hits validated by neighbour resolution");
        return out;
    }

    private Map<String, Object> bootFlowFunctions() {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        Listing listing = currentProgram.getListing();
        // Top direct-call targets (printf-like identification, as before).
        java.util.Map<String, Integer> counts = new java.util.HashMap<String, Integer>();
        java.util.Map<String, Address> byKey = new java.util.HashMap<String, Address>();
        InstructionIterator scan = listing.getInstructions(true);
        while (scan.hasNext()) {
            Instruction ins = scan.next();
            if (ins.getFlowType().isCall()) {
                for (Reference r : ins.getReferencesFrom()) {
                    if (r.getReferenceType().isCall() && r.getToAddress() != null) {
                        String key = r.getToAddress().toString();
                        counts.put(key, Integer.valueOf(counts.getOrDefault(key, Integer.valueOf(0)).intValue() + 1));
                        byKey.put(key, r.getToAddress());
                    }
                }
            }
        }
        List<Map.Entry<String, Integer>> sorted =
            new ArrayList<Map.Entry<String, Integer>>(counts.entrySet());
        sorted.sort((a, b) -> Integer.compare(b.getValue().intValue(), a.getValue().intValue()));
        List<Map<String, Object>> top = new ArrayList<Map<String, Object>>();
        List<Address> topAddrs = new ArrayList<Address>();
        for (int i = 0; i < Math.min(8, sorted.size()); i++) {
            Map<String, Object> t = new LinkedHashMap<String, Object>();
            t.put("offset", off(byKey.get(sorted.get(i).getKey())));
            t.put("calls", sorted.get(i).getValue());
            top.add(t);
            topAddrs.add(byKey.get(sorted.get(i).getKey()));
        }
        out.put("topCallTargets", top);

        List<Map<String, Object>> fns = new ArrayList<Map<String, Object>>();
        long lo = 0x60000, hi = 0x72000;
        InstructionIterator it = listing.getInstructions(true);
        while (it.hasNext() && fns.size() < 220) {
            Instruction ins = it.next();
            Address entry = ins.getAddress();
            long entryOff = entry.subtract(currentProgram.getMinAddress());
            if (entryOff < lo || entryOff > hi) {
                continue;
            }
            Function fn = currentProgram.getFunctionManager().getFunctionAt(entry);
            if (fn == null) {
                continue;
            }
            // Only emit each function once (at its entry instruction).
            if (!fn.getEntryPoint().equals(entry)) {
                continue;
            }
            Map<String, Object> rec = new LinkedHashMap<String, Object>();
            rec.put("entryOffset", off(entry));
            rec.put("bodySize", Integer.valueOf((int) fn.getBody().getNumAddresses()));
            List<String> callees = new ArrayList<String>();
            int[] topCalls = new int[topAddrs.size()];
            InstructionIterator body = listing.getInstructions(fn.getBody(), true);
            while (body.hasNext()) {
                Instruction bi = body.next();
                if (bi.getFlowType().isCall()) {
                    for (Reference r : bi.getReferencesFrom()) {
                        if (r.getReferenceType().isCall() && r.getToAddress() != null) {
                            String co = off(r.getToAddress());
                            if (!callees.contains(co)) {
                                callees.add(co);
                            }
                            for (int ti = 0; ti < topAddrs.size(); ti++) {
                                if (topAddrs.get(ti).equals(r.getToAddress())) {
                                    topCalls[ti]++;
                                }
                            }
                        }
                    }
                }
            }
            rec.put("callees", callees);
            List<Integer> tc = new ArrayList<Integer>();
            for (int c : topCalls) {
                tc.add(Integer.valueOf(c));
            }
            rec.put("topTargetCalls", tc);
            fns.add(rec);
        }
        out.put("functions", fns);
        out.put("scope", "sweep-created functions with entry file-offset in [0x60000,0x72000]; "
                + "direct callees only; printf-like identification by call frequency");
        return out;
    }

    private Map<String, Object> scanIndirectControlFlow() {
        Map<String, Object> m = new LinkedHashMap<String, Object>();
        int blr = 0;
        int br = 0;
        int ret = 0;
        Listing listing = currentProgram.getListing();
        InstructionIterator ii = listing.getInstructions(true);
        while (ii.hasNext()) {
            Instruction ins = ii.next();
            String mnem = ins.getMnemonicString().toLowerCase();
            if (mnem.equals("blr")) {
                blr++;
            } else if (mnem.equals("br")) {
                br++;
            } else if (mnem.equals("ret")) {
                ret++;
            }
        }
        m.put("blrCount", Integer.valueOf(blr));
        m.put("brCount", Integer.valueOf(br));
        m.put("retCount", Integer.valueOf(ret));
        m.put("scope", "full-image bounded mnemonic count (indirect-branch presence only; no exhaustive target resolution)");
        return m;
    }

    private String off(Address a) {
        long v = a.subtract(currentProgram.getMinAddress());
        return String.format("0x%x", v);
    }

    private String sha256Program() {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            Memory mem = currentProgram.getMemory();
            byte[] buf = new byte[8192];
            Address addr = mem.getMinAddress();
            while (addr != null && addr.compareTo(mem.getMaxAddress()) <= 0) {
                int n = Math.min(buf.length, (int) mem.getMaxAddress().subtract(addr) + 1);
                int got = mem.getBytes(addr, buf, 0, n);
                if (got > 0) {
                    md.update(buf, 0, got);
                }
                try {
                    addr = addr.add(got > 0 ? got : 1);
                } catch (Exception e) {
                    break;
                }
            }
            byte[] dig = md.digest();
            StringBuilder sb = new StringBuilder();
            for (byte b : dig) {
                sb.append(String.format("%02x", b));
            }
            return sb.toString();
        } catch (Exception e) {
            return "unavailable:" + e.getMessage();
        }
    }

    private String toJson(Object o) {
        StringBuilder sb = new StringBuilder();
        writeJson(o, sb, 0);
        sb.append("\n");
        return sb.toString();
    }

    @SuppressWarnings("unchecked")
    private void writeJson(Object o, StringBuilder sb, int indent) {
        if (o == null) {
            sb.append("null");
            return;
        }
        if (o instanceof String) {
            sb.append('"').append(esc((String) o)).append('"');
            return;
        }
        if (o instanceof Number || o instanceof Boolean) {
            sb.append(o.toString());
            return;
        }
        if (o instanceof Map) {
            sb.append("{\n");
            Map<String, Object> m = (Map<String, Object>) o;
            int i = 0;
            for (Map.Entry<String, Object> e : m.entrySet()) {
                pad(sb, indent + 2);
                sb.append('"').append(esc(e.getKey())).append('"').append(": ");
                writeJson(e.getValue(), sb, indent + 2);
                if (++i < m.size()) {
                    sb.append(',');
                }
                sb.append('\n');
            }
            pad(sb, indent);
            sb.append('}');
            return;
        }
        if (o instanceof List) {
            sb.append("[\n");
            List<?> l = (List<?>) o;
            for (int i = 0; i < l.size(); i++) {
                pad(sb, indent + 2);
                writeJson(l.get(i), sb, indent + 2);
                if (i + 1 < l.size()) {
                    sb.append(',');
                }
                sb.append('\n');
            }
            pad(sb, indent);
            sb.append(']');
            return;
        }
        sb.append('"').append(esc(String.valueOf(o))).append('"');
    }

    private void pad(StringBuilder sb, int n) {
        for (int i = 0; i < n; i++) {
            sb.append(' ');
        }
    }

    private String esc(String s) {
        return s.replace("\\", "\\\\")
                .replace("\"", "\\\"")
                .replace("\n", "\\n")
                .replace("\r", "\\r")
                .replace("\t", "\\t");
    }

    private String toText(Map<String, Object> root) {
        StringBuilder sb = new StringBuilder();
        sb.append("M30 S-Boot Ghidra evidence\n");
        sb.append("program=").append(root.get("program")).append("\n");
        sb.append("language=").append(root.get("language")).append("\n");
        sb.append("imageBase=").append(root.get("imageBase")).append("\n");
        sb.append("sha256=").append(root.get("programSha256")).append("\n");
        sb.append("indirectControlFlow=").append(root.get("indirectControlFlow")).append("\n");
        sb.append("handoffLastInstruction=").append(root.get("handoffLastInstruction")).append("\n");
        sb.append("anchors:\n");
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> anchors = (List<Map<String, Object>>) root.get("anchors");
        for (Map<String, Object> a : anchors) {
            sb.append(" - ").append(a.get("string")).append(" found=").append(a.get("found"));
            if (Boolean.TRUE.equals(a.get("found"))) {
                sb.append(" offset=").append(a.get("fileOffset")).append(" xrefs=").append(a.get("xrefCount"));
            }
            sb.append("\n");
        }
        sb.append("optional anchors found:\n");
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> optional = (List<Map<String, Object>>) root.get("optionalAnchors");
        for (Map<String, Object> a : optional) {
            if (Boolean.TRUE.equals(a.get("found"))) {
                sb.append(" - ").append(a.get("string")).append(" offset=").append(a.get("fileOffset")).append("\n");
            }
        }
        return sb.toString();
    }

    private void writeFile(File f, String s) throws Exception {
        FileOutputStream fos = new FileOutputStream(f);
        try {
            fos.write(s.getBytes(StandardCharsets.UTF_8));
        } finally {
            fos.close();
        }
    }
}
