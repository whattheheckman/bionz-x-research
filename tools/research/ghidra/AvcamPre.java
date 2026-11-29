// Pre-analysis setup for a raw ORIL av-cam.bin: Thumb by default, aggressive instruction finder on.
// @category A6400.Research
import ghidra.app.script.GhidraScript;
import ghidra.program.model.lang.Register;
import ghidra.program.model.listing.ProgramContext;
import java.math.BigInteger;

public class AvcamPre extends GhidraScript {
    @Override
    public void run() throws Exception {
        ProgramContext ctx = currentProgram.getProgramContext();
        Register tmode = ctx.getRegister("TMode");
        ctx.setValue(tmode, currentProgram.getMinAddress(), currentProgram.getMaxAddress(), BigInteger.ONE);
        setAnalysisOption(currentProgram, "ARM Aggressive Instruction Finder", "true");
        println("AvcamPre: TMode=1 over the whole image; aggressive instruction finder enabled");
    }
}
