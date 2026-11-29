// Report references into given VA ranges, with the referencing function and nearby instructions.
// Args: <output.txt> <name:startVA:endVA> [...]   (VAs in hex, end exclusive)
// @category A6400.Research
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceIterator;
import java.io.PrintWriter;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.LinkedHashSet;
import java.util.Set;

public class XrefReport extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        Path out = Path.of(args[0]);
        if (Files.exists(out)) {
            throw new IllegalArgumentException("Refusing to overwrite " + out);
        }
        Listing listing = currentProgram.getListing();
        try (PrintWriter w = new PrintWriter(Files.newBufferedWriter(out))) {
            w.printf("program %s sha256 %s functions %d%n", currentProgram.getName(),
                currentProgram.getExecutableSHA256(), currentProgram.getFunctionManager().getFunctionCount());
            for (int i = 1; i < args.length; i++) {
                String[] p = args[i].split(":");
                long start = Long.parseLong(p[1], 16), end = Long.parseLong(p[2], 16);
                w.printf("%n=== range %s 0x%08X..0x%08X%n", p[0], start, end);
                Set<Function> funcs = new LinkedHashSet<>();
                int count = 0;
                for (long va = start; va < end; va++) {
                    Address a = toAddr(va);
                    ReferenceIterator it = currentProgram.getReferenceManager().getReferencesTo(a);
                    while (it.hasNext()) {
                        Reference r = it.next();
                        count++;
                        Address from = r.getFromAddress();
                        Function f = getFunctionContaining(from);
                        Instruction ins = listing.getInstructionAt(from);
                        w.printf("  ref to 0x%08X from 0x%08X type %s func %s :: %s%n", va, from.getOffset(),
                            r.getReferenceType(), f == null ? "-" : String.format("0x%08X", f.getEntryPoint().getOffset()),
                            ins == null ? "(data)" : ins.toString());
                        if (f != null) {
                            funcs.add(f);
                        }
                    }
                }
                w.printf("  total refs %d, functions %d%n", count, funcs.size());
                for (Function f : funcs) {
                    w.printf("%n  --- function 0x%08X (%d bytes)%n", f.getEntryPoint().getOffset(),
                        f.getBody().getNumAddresses());
                    int n = 0;
                    for (Instruction ins : listing.getInstructions(f.getBody(), true)) {
                        w.printf("    0x%08X  %s%n", ins.getAddress().getOffset(), ins);
                        if (++n >= 160) {
                            w.println("    ... (truncated)");
                            break;
                        }
                    }
                }
            }
        }
        println("XrefReport written to " + out);
    }
}
