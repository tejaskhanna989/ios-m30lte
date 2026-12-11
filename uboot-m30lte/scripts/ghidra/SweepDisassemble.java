// @category M30
// Headless pre-script: linear-sweep disassembly of the whole raw image and
// function creation at direct-call targets. Raw BinaryLoader imports have no
// entry point, so default auto-analysis only disassembles code reachable
// from address 0 and therefore creates almost no data references. Sweeping
// first gives the analyzers instructions everywhere; the exporter then sees
// the reference manager's string xrefs. Garbage instructions in data regions
// are an accepted side effect of a raw sweep and are labelled as such in the
// exported evidence types.

import ghidra.app.script.GhidraScript;
import ghidra.program.disassemble.Disassembler;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.symbol.Reference;

import java.util.ArrayList;
import java.util.List;

public class SweepDisassemble extends GhidraScript {

    @Override
    protected void run() throws Exception {
        Listing listing = currentProgram.getListing();
        Address min = currentProgram.getMinAddress();
        Address max = currentProgram.getMaxAddress();
        Disassembler dis = Disassembler.getDisassembler(currentProgram, monitor, null);

        long swept = 0;
        Address addr = min;
        while (addr != null && addr.compareTo(max) <= 0) {
            if (listing.getInstructionAt(addr) == null) {
                dis.disassemble(addr, null);
                swept++;
            }
            if (addr.getOffset() >= max.getOffset()) {
                break;
            }
            addr = addr.add(4);
            if (monitor.isCancelled()) {
                break;
            }
        }
        println("SweepDisassemble: disassembly starts=" + swept);

        // Create functions at direct-call targets so function boundaries and
        // xref-to-function evidence exist for the exporter.
        List<Address> targets = new ArrayList<Address>();
        InstructionIterator it = listing.getInstructions(true);
        while (it.hasNext()) {
            Instruction ins = it.next();
            if (ins.getFlowType().isCall()) {
                for (Reference r : ins.getReferencesFrom()) {
                    Address t = r.getToAddress();
                    if (t != null && currentProgram.getFunctionManager().getFunctionAt(t) == null) {
                        targets.add(t);
                    }
                }
            }
        }
        int made = 0;
        for (Address t : targets) {
            try {
                if (createFunction(t, null) != null) {
                    made++;
                }
            } catch (Exception e) {
                // Overlapping or invalid targets are expected in a raw sweep.
            }
        }
        println("SweepDisassemble: call targets=" + targets.size() + " functionsMade=" + made);
    }
}
