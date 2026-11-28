// Calls the original GPView routines. No numerical implementation is duplicated here.
#include "ReadG09fchk.h"
#include "ReadG09wfx.h"
#include "AnaDensityMatrix.h"
#include "ReadG09rwf.h"

int main(int argc, char** argv) {
    if (argc < 5) return 2;
    std::string job=argv[1], input=argv[2], out=argv[3], log=argv[4];
    readg09fchk f;
    if (job=="rwf") {
        readg09rwf r;
        r.setup(out,input,4);
        int record=std::stoi(log);
        if (record==633) r.get001(2);
        else if (record==635) r.get005(2,2,1,2,3);
        else if (record==522) r.get004();
        else if (record==524 || record==526) r.get003(record);
        else r.get002(record);
    }
    else if (job=="mo") f.fchk2wfxRestrictClosedShell(input,out);
    else if (job=="mo-u") f.fchk2wfxUnrestrictClosedShell(input,out);
    else if (job=="no") f.computeNO(input,log,out);
    else if (job=="ndo") f.computeNDO(input,log,out);
    else if (job=="no-rho") f.computerhoNO(input,log,out);
    else if (job=="ndo-rho") f.computerhoNDO(input,log,out);
    else if (job=="no-u") f.computerhoNOURCS(input,log,out);
    else if (job=="ndo-u") f.computerhoNDOURCS(input,log,out);
    else if (job=="nto") f.computentoRCS(input,log,out);
    else if (job=="nto-tdm") f.computeNTObyTDMAO(input,log,out);
    else if (job=="nto-u") f.computeNTObyTDMAOURCS(input,log,out);
    else if (job=="ct") {
        anadensitymatrix d;
        d.getChargeTransferNumberMatrix(out+"/tdm.txt",input,out+"/overlap.txt",out,0);
        d.getSimplifiedTDM(out+"/tdm.txt",input,out,1);
        d.getSimplifiedTDM(out+"/tdm.txt",input,out,2);
    } else if (job=="bonds" || job=="bonds-mayer" || job=="bonds-wiberg" || job=="bonds-mulliken") {
        anadensitymatrix d;
        bool explicit_density = std::ifstream(out+"/alpha.txt").good();
        int first=job=="bonds-wiberg" ? 1 : job=="bonds-mulliken" ? 2 : 0;
        int last=job=="bonds" ? 3 : first+1;
        for (int i=first;i<last;++i)
            d.computeMayerBondOrder(out+"/overlap.txt",explicit_density ? out+"/alpha.txt" : "",
                                   explicit_density ? out+"/beta.txt" : "",input,out,i);
    } else {
        readg09wfx w;
        std::vector<double> c;
        w.getMolecular_Orbital_Primitive_Coefficients(input,c,job.find("-u")!=std::string::npos ? 1 : 0);
        if (job=="density") w.wfx2totaldensitycube(input,out,c,log);
        else if (job=="gradient") w.wfx2Gradientdensity(input,out,c);
        else if (job=="laplacian") w.wfx2Laplaciandensity(input,out,c);
        else if (job=="orbital") w.wfx2orbcube(input,out,std::stoi(log),c);
        else if (job=="hole") w.wfx2NTOHoleParticledensityFullcube(input,out,0,c);
        else if (job=="particle") w.wfx2NTOHoleParticledensityFullcube(input,out,1,c);
        else if (job=="transition") w.wfx2NTOTransitiondensityFullcube(input,out,c);
        else if (job=="attachment") w.wfx2NDOAttDetdensitycube(input,out,1,c);
        else if (job=="detachment") w.wfx2NDOAttDetdensitycube(input,out,0,c);
        else if (job=="density-u") w.wfx2totaldensityalphabetacube(input,out,c,std::stoi(log),argv[5]);
        else if (job=="gradient-u") w.wfx2gradientnormdensityalphabetacube(input,out,c,std::stoi(log));
        else if (job=="laplacian-u") w.wfx2Laplaciandensityalphabetacube(input,out,c,std::stoi(log));
        else if (job=="ntodensity-u") w.wfx2NTOHoleParticledensityalphabetatotalspin(input,out,log,argv[5],"full",c);
        else if (job=="ndodensity-u") w.wfx2NDOAttDetdensitycubealphabetatotalspin(input,out,log,argv[5],c);
        else return 2;
    }
}
