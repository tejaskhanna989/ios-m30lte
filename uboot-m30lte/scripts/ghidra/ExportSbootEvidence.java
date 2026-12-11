// @category M30
// @menupath Tools.M30.Export S-Boot Evidence
// Headless-safe Ghidra post-script: exports bounded, machine-readable evidence
// about Android header parsing, signature call graph, and kernel handoff.
// Usage (headless): -postScript ExportSbootEvidence.java /tmp/ghout

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.mem.Memory;
import ghidra.program.model.scalar.Scalar;
import ghidra.util.task.TaskMonitor;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;

public class ExportSbootEvidence extends GhidraScript {

    private static final String[] ANCHORS = {
        "ANDROID!",
        "boot.img",
        "recovery.img",
        "kernel size = 0x%x, ramdisk size = 0x%x",
        "Invalid DTB length",
        "loading boot image from %d..",
        "Starting kernel",
        "Verify_Signature_With_Signingtype",
        "pit_check_signature",
        "pit_check_system_signature"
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

        Map<String, Object> root = new LinkedHashMap<String, Object>();
        root.put("schema", "m30-sboot-ghidra-evidence-v1");
        root.put("program", currentProgram.getName());
        root.put("language", currentProgram.getLanguageID().getIdAsString());
        root.put("imageBase", "0x" + currentProgram.getImageBase().toString());
        root.put("minAddress", "0x" + currentProgram.getMinAddress().toString());
        root.put("maxAddress", "0x" + currentProgram.getMaxAddress().toString());

        // program sha256 from bytes (best effort)
        root.put("programSha256", sha256Program());

        List<Map<String, Object>> anchors = new ArrayList<Map<String, Object>>();
        for (String s : ANCHORS) {
            anchors.add(findAnchor(s));
        }
        root.put("anchors", anchors);

        // function-level evidence for signature symbols
        List<Map<String, Object>> sigFuncs = new ArrayList<Map<String, Object>>();
        sigFuncs.add(functionEvidence("Verify_Signature_With_Signingtype"));
        sigFuncs.add(functionEvidence("pit_check_signature"));
        sigFuncs.add(functionEvidence("pit_check_system_signature"));
        root.put("signatureFunctions", sigFuncs);

        // handoff/boot anchors
        root.put("handoffAnchor", functionEvidence("Starting kernel"));

        // bounded indirect-branch/call scan summary
        root.put("indirectControlFlow", scanIndirectControlFlow());

        // write JSON (manual, no external deps)
        File json = new File(dir, "sboot_evidence.json");
        writeFile(json, toJson(root));

        // human summary
        File txt = new File(dir, "sboot_evidence.txt");
        writeFile(txt, toText(root));

        println("Wrote " + json.getAbsolutePath());
        println("Wrote " + txt.getAbsolutePath());
    }

    private Map<String, Object> findAnchor(String needle) throws Exception {
        Map<String, Object> m = new LinkedHashMap<String, Object>();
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
        m.put("xrefs", refs);
        m.put("xrefCount", Integer.valueOf(refs.size()));
        return m;
    }

    private Address findAscii(String needle) throws Exception {
        Memory mem = currentProgram.getMemory();
        byte[] pat = needle.getBytes(StandardCharsets.US_ASCII);
        Address start = mem.getMinAddress();
        Address found = mem.findBytes(start, pat, null, true, monitor);
        return found;
    }

    private Map<String, Object> functionEvidence(String nameHint) throws Exception {
        Map<String, Object> m = new LinkedHashMap<String, Object>();
        m.put("nameHint", nameHint);
        // find by symbol name first
        Function fn = findFunctionByName(nameHint);
        Address strAddr = findAscii(nameHint);
        if (strAddr != null) {
            m.put("stringOffset", off(strAddr));
            // if no direct symbol, try function containing xref to string
            if (fn == null) {
                ReferenceIterator it = currentProgram.getReferenceManager().getReferencesTo(strAddr);
                while (it.hasNext() && fn == null) {
                    Reference r = it.next();
                    fn = currentProgram.getFunctionManager().getFunctionContaining(r.getFromAddress());
                }
                if (fn != null) m.put("resolvedVia", "xref-to-string");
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

        // callers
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

        // sample instructions (first 48)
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

        // returns / tail behavior summary
        m.put("returns", summarizeReturns(fn));
        return m;
    }

    private Map<String, Object> summarizeReturns(Function fn) {
        Map<String, Object> r = new LinkedHashMap<String, Object>();
        int rets = 0; int br = 0;
        Listing listing = currentProgram.getListing();
        InstructionIterator ii = listing.getInstructions(fn.getBody(), true);
        while (ii.hasNext()) {
            Instruction ins = ii.next();
            String mnem = ins.getMnemonicString().toLowerCase();
            if (mnem.equals("ret")) rets++;
            if (mnem.startsWith("b.") || mnem.equals("cbz") || mnem.equals("cbnz") || mnem.equals("tbz") || mnem.equals("tbnz")) br++;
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

    private Map<String, Object> scanIndirectControlFlow() {
        Map<String, Object> m = new LinkedHashMap<String, Object>();
        int blr = 0; int br = 0; int ret = 0;
        Listing listing = currentProgram.getListing();
        InstructionIterator ii = listing.getInstructions(true);
        while (ii.hasNext()) {
            Instruction ins = ii.next();
            String m =nem = ins.getMnemonicString().toLowerCase();
            if (mnem.equals("blr")) blr++;
            else if (mnem.equals("br")) br++;
            else if (mnem.equals("ret")) ret++;
        }
        m.put("blrCount", Integer.valueOf(blr));
        m.put("brCount", Integer.valueOf(br));
        m.put("retCount", Integer.valueOf(ret));
        m.put("scope", "full-image bounded mnemonic count (indirect-branch presence only; no exhaustive target resolution)");
        return m;
    }

    private String off(Address a) {
        long v = a.subtract(currentProgram.getImageBase());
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
                if (got > 0) md.update(buf, 0, got);
                try { addr = addr.add(got > 0 ? got : 1); } catch (Exception e) { break; }
            }
            byte[] dig = md.digest();
            StringBuilder sb = new StringBuilder();
            for (byte b : dig) sb.append(String.format("%02x", b));
            return sb.toString();
        } catch (Exception e) {
            return "unavailable:" + e.getMessage();
        }
    }

    // minimal JSON writer (no external libs)
    private String toJson(Object o) { StringBuilder sb = new StringBuilder(); writeJson(o, sb, 0); sb.append("\n"); return sb.toString(); }
    @SuppressWarnings("unchecked")
    private void writeJson(Object o, StringBuilder sb, int indent) {
        if (o == null) { sb.append("null"); return; }
        if (o instanceof String) { sb.append('"').append(esc((String)o)).append('"'); return; }
        if (o instanceof Number || o instanceof Boolean) { sb.append(o.toString()); return; }
        if (o instanceof Map) {
            sb.append("{\n");
            Map<String,Object> m = (Map<String,Object>) o;
            int i=0; for (Map.Entry<String,Object> e : m.entrySet()) {
                pad(sb, indent+2); sb.append('"').append(esc(e.getKey())).append('"').append(": "); writeJson(e.getValue(), sb, indent+2);
                if (++i < m.size()) sb.append(',');
                sb.append('\n');
            }
            pad(sb, indent); sb.append('}'); return;
        }
        if (o instanceof List) {
            sb.append("[\n");
            List<?> l = (List<?>) o;
            for (int i=0;i<l.size();i++) { pad(sb, indent+2); writeJson(l.get(i), sb, indent+2); if (i+1<l.size()) sb.append(','); sb.append('\n'); }
            pad(sb, indent); sb.append(']'); return;
        }
        sb.append('"').append(esc(String.valueOf(o))).append('"');
    }
    private void pad(StringBuilder sb,int n){ for(int i=0;i<n;i++) sb.append(' '); }
    private String esc(String s){ return s.replace("\\","\\\\").replace("\"","\\\"").replace("\n","\\n").replace("\r","\\r").replace("\t","\\t"); }

    private String toText(Map<String,Object> root) {
        StringBuilder sb = new StringBuilder();
        sb.append("M30 S-Boot Ghidra evidence\n");
        sb.append("program=").append(root.get("program")).append("\n");
        sb.append("language=").append(root.get("language")).append("\n");
        sb.append("imageBase=").append(root.get("imageBase")).append("\n");
        sb.append("sha256=").append(root.get("programSha256")).append("\n");
        sb.append("anchors:\n");
        @SuppressWarnings("unchecked")
        List<Map<String,Object>> anchors = (List<Map<String,Object>>) root.get("anchors");
        for (Map<String,Object> a: anchors) {
            sb.append(" - ").append(a.get("string")).append(" found=").append(a.get("found"));
            if (Boolean.TRUE.equals(a.get("found"))) sb.append(" offset=").append(a.get("fileOffset")).append(" xrefs=").append(a.get("xrefCount"));
            sb.append("\n");
        }
        return sb.toString();
    }

    private void writeFile(File f, String s) throws Exception {
        FileOutputStream fos = new FileOutputStream(f);
        try { fos.write(s.getBytes(StandardCharsets.UTF_8)); } finally { fos.close(); }
    }
}
