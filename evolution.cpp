// Ten years, one time axis. Render with evolution.py from reconciled CSV tables.
#include "canvas.hpp"
#include <set>
#include <sstream>

using Counts = map<string,int>;
using Row = vector<string>;
constexpr int N = 10;
constexpr Color rose=0xF28DAD, lime=0xCAEB8C;
const map<string,Color> hues={{"Julia",mint},{"Python",blue},{"Ruby",coral},{"TeX",purple},
    {"Swift",gold},{"HTML",rose},{"Starlark",lime},{"JavaScript",0x8ADCCD}};
Color hue(string name){
    auto c=hues.find(name);
    return c==hues.end()?Color(0x96A9BD):c->second;
}
struct Year {
    int total,days,commits,prs,repos,orgs,people,merged,priv,code;
    string end,repo,org,person;
    int rs,os,ps,ties,shared,restricted,reviews,comments,streak;
    Counts langs, touches;
};
int at(const Counts &c,const string &k) {auto it=c.find(k);return it==c.end()?0:it->second;}
vector<string> ordered(const Counts &c) {
    vector<string> v;
    for(auto& [k,n]:c)if(n>0)v.push_back(k);
    sort(v.begin(),v.end(),[&](auto& a,auto& b){return c.at(a)==c.at(b)?a<b:c.at(a)>c.at(b);});
    return v;
}
string yr(int i){return to_string(2017+i);}
string pct(double k) {return to_string(int(round(k*100)))+"%";}
vector<Row> csvRows(string path) {
    ifstream f(path); if(!f)throw runtime_error("Missing table");
    vector<Row> rows;
    string s; getline(f,s);
    while(getline(f,s)) {
        istringstream l(s); Row r;
        string field;while(getline(l,field,',')) r.push_back(field);
        rows.push_back(r);
    }
    return rows;
}

struct Decade:Canvas {
    Year y[N]{};
    struct Leader {
        string repo,org,privateRepo,partner;
        int repoScore,orgScore,privateScore,partnerScore;
    };
    struct Review { int prs,copilot,rabbit,lower,upper; };
    bool named,profile;
    vector<Row> credits;
    int signedCount=0, ownCount=0, signedYear=0, ownYear=0;
    string rate;
    Leader namesByYear[N+1]{};
    Review reviews[N]{};
    Counts edits;
    vector<string> codes;
    int peak=0,highJulia=0,highPartner=0,sum=0;
    double t=0;
    explicit Decade(string dir,bool showNames,bool publicFilm):named(showNames),profile(publicFilm){
        auto annual=csvRows(dir+"/film.csv");
        if(annual.size()!=N)throw runtime_error("Expected ten complete annual data rows");
        for(int i=0;i<N;i++){
            auto &r=annual[i];
            auto n=[&](int j){return stoi(r.at(j));};
            if(n(0)!=2017+i)throw runtime_error("Unexpected year");
            y[i]={n(1),n(2),n(3),n(4),n(5),n(6),n(7),n(8),n(9),n(10),
                  r[11],r[12],r[14],r[16],n(13),n(15),n(17),n(18),n(19),
                  n(20),n(21),n(22),n(23),{},{}};
            sum+=y[i].total;
            if(y[i].total>y[peak].total)peak=i;
            if(y[i].people>y[highPartner].people)highPartner=i;
        }
        if(named){
            auto leaders=csvRows(dir+(profile?"/public_leaders.csv":"/named_leaders.csv"));
            auto ai=csvRows(dir+(profile?"/signatures.csv":"/ai_review.csv"));
            if(profile){
                credits=csvRows(dir+"/tools.csv");
                if(credits.size()!=3)throw runtime_error("Expected three tools");
            }
            if(leaders.size()!=N+1 || ai.size()!=N)throw runtime_error("Missing private data");
            for(int i=0;i<=N;i++){
                const Row &r=leaders[i];
                if(r.size()!=9 || r[0]!=(i<N?yr(i):"all"))throw runtime_error("Invalid private data");
                namesByYear[i]={r[1],r[3],r[5],r[7],stoi(r[2]),stoi(r[4]),stoi(r[6]),stoi(r[8])};
                if(i==N)break;
                if(stoi(r[2])!=y[i].rs || stoi(r[4])!=y[i].os || stoi(r[8])!=y[i].ps)
                    throw runtime_error("The named leaders disagree with the yearly totals");
                const Row &a=ai[i];
                if(profile){
                    if(a.size()!=4||a[0]!=yr(i))throw runtime_error("Invalid signature data");
                    ownYear=stoi(a[1]); ownCount+=ownYear;
                    signedYear=stoi(a[2]); signedCount+=signedYear;
                    rate=a[3];
                    continue;
                }
                if(a.size()<6 || a[0]!=yr(i))throw runtime_error("Review data is incomplete");
                reviews[i]={stoi(a[1]),stoi(a[2]),stoi(a[3]),stoi(a[4]),stoi(a[5])};
            }
        }
        for(auto& r:csvRows(dir+"/languages.csv")){
            auto &item=y[stoi(r[0])-2017];
            item.langs[r[1]]=stoi(r[2]);
            item.touches[r[1]]=stoi(r[6]); edits[r[1]]+=stoi(r[6]);
        }
        codes=ordered(edits);
        for(int i=0;i<N;i++) if(share(i,"Julia")>share(highJulia,"Julia"))highJulia=i;
    }
    double share(int i,string name) {return at(y[i].langs,name)/double(max(1,y[i].commits));}
    void frame(){
        const double z[]={0,6,16,32,42,54,64,72,named?78.:82.,profile?85.5:named?84.:90.,90};
        const string parts[]={"Prologue","Annual activity","Primary languages","Commit mix",
                              "Files changed","Projects","Collaboration","This year",
                              profile?"AI credits":named?"AI reviews":"Epilogue","Epilogue"};
        int segments=named?10:9;
        int a=0;while(a<segments-1&&t>=z[a+1])++a;
        opacity=smooth(90,89.16,t);
        V p={104,82};
        line(p+V{0,-14},p+V{0,14},mint,1,3.5);
        path({p+V{0,11},p+V{19,-4},p+V{19,-13}},mint,1,3.5);
        for(auto v:{V{0,-14},V{0,14},V{19,-13}}){dot(p+v,6,mint);dot(p+v,2.5,ink);}
        text("GitHub",147,94,35,paper,fontBold,0,-1);
        caption("/ 2017 – 2026",302,92,mint);
        if(named&&!profile){
            ring({859,76},9,gold,.9,3);
            rect(846,76,26,20,gold);dot({859,85},3,ink);
            caption("Private copy",893,92,gold,0,1,22);
        }
        caption("Through "+dayname(y[9].end)+" 2026",1820,92,mist,1);
        double enter=gate(z[a]-.1,z[a+1]+.1,t,.29);
        caption(pad(a+1),99,1001,mint,0,enter);
        caption(parts[a],187,1001,mist,0,enter);
        for(int j=0;j<segments;++j){
            double x=710+12.5*z[j],w=(z[j+1]-z[j])*12.5-13;
            rect(x,990,w,3,mist,.2);
            rect(x,990,w*ramp(z[j],z[j+1],t),3,mint);
        }
        opacity=1;
    }
    void opening(){
        if(t>=6.7)return;
        double fade=smooth(5.50,4.86,t);
        glow({1370,520},590,purple,.09*fade);
        // Ten illuminated contours, with radius modulated by the annual totals.
        for(int j=0;j<N;j++){
            double phase=(j-4.5)*.103;
            double flatten=smooth(5.02+.035*j,6.34+.035*j,t);
            Color c=mix(mint,purple,j/9.);
            if(j==peak)c=gold;
            vector<V> linePts;
            for(int k=0;k<252;k++){
                double u=tau*k/251., v=u+phase+.43*t;
                double scale=(260+77.*y[j].total/y[peak].total+31*cos(v*5+phase+1.1*t));
                double r=scale+33*sin(3*v+t*1.4)+14*cos(6*v+t*.44);
                V point={1345+cos(u+.22*sin(v*4))*r+151*phase,
                          511+sin(u)*r+phase*139+40*sin(3*v)};
                V dst={158+j*177.+37*cos(u),853-420.*y[j].total/y[peak].total*(.5+.5*sin(u))};
                linePts.push_back(mix(point,dst,flatten));
            }
            path(linePts,c,.15*(1-flatten),15);
            path(linePts,c,.88*(1-flatten),2.7);
            for(int k=0;k<251;k+=4){
                double light=pow(.5+.5*sin(k*.026-t*1.85+phase),5.);
                dot(linePts[k],2.3+3.3*light,mix(c,paper,light*.65),.94*(1-flatten));
            }
            V p=linePts[int(fmod(t*.186+.085*j,1.)*251)];
            glow(p,57,c,.5*(1-flatten));dot(p,7.5,paper,1-flatten);
        }
        opacity=fade;
        text("A decade",87,456+38*exp(-t*3),181,paper,fontBold,0,-9);
        text("in",91,654+40*exp(-t*2),181,paper,fontBold,0,-9);
        text("code.",280,654+40*exp(-t*2),201,mint,fontItalic,0,-10);
        caption("Ten years of GitHub activity",103,773,mist,0,ease(.72,2.2,t));
        opacity=1;
    }
    void activity(){
        if(t<5.74||t>=16)return;
        double a=gate(5.74,16,t,.54);
        opacity=a;
        int index=min(9,int(ramp(6.25,12.36,t)*10));
        int count=0;for(int k=0;k<=index;k++)count+=y[k].total;
        double width=text(num(count),94,287,139,paper,fontBold,0,-6);
        text("contributions",131+width,285,59,mint,fontItalic,0,-2);
        text("Peak year",1818,211,32,mist,fontRegular,1,-.6,ease(12.7,13.4,t));
        text(yr(peak),1818,290,77,gold,fontBold,1,-3,ease(12.7,13.4,t));
        for(int j=0;j<N;j++){
            double show=ease(6.25+.611*j,7.11+.611*j,t);
            double x=158+j*177.;
            Color c=j==peak?gold:mix(mint,purple,j/12.);
            double h=438.*show*y[j].total/y[peak].total;
            for(int k=1;k<6;k++)
                line({x-65,829-k*82.},{x+65,829-k*82.},mist,.12,1);
            for(int k=0;k<11;k++){
                double q=x-51+k*10.2;
                line({q,830},{q,830-h},c,(.42+.47*k/10.)*show,6.);
            }
            text(num(y[j].total),x,796-h,33,paper,fontBold,.5,-.6,show);
            text(yr(j),x,895,34,c,mono,.5,0,.42+.58*show);
        }
        opacity=1;
    }
    void race(){
        if(t<16||t>=32)return;
        opacity=gate(16,32,t,.4);
        int i=clamp(int((t-16)/1.55),0,9), prev=max(0,i-1);
        double k=smooth(16+1.55*i,16.56+1.55*i,t);
        auto current=ordered(y[i].langs), old=ordered(y[prev].langs);
        // A rank has a fixed lane. Keep actual annual labels and counts intact
        // while only the bar lengths ease from one year's observation to the next.
        caption("Commit credits by repository primary language",101,201,mist);
        int observed=k<.5?prev:i;
        text(yr(observed),85,458,191,paper,fontBold,0,-11);
        text(num(y[observed].commits),98,615,87,mint,fontItalic,0,-4);
        text("credited commits",103,683,43,mist,fontRegular,0,-1);
        for(int rank=0;rank<5;rank++){
            string before=rank<(int)old.size()?old[rank]:"";
            string after=rank<(int)current.size()?current[rank]:"";
            string lang=k<.5?before:after;
            double top=306+rank*124;
            double left=786,amount=1018*lerp1(share(prev,before),share(i,after),k);
            double alpha=before==after?1.:smooth(.01,.41,abs(.5-k));
            Color c=mix(hue(before),hue(after),k);
            if(!lang.empty()){
                text(lang,left,top,43,paper,fontRegular,0,-1,alpha);
                text(num(at(y[observed].langs,lang)),1810,top,48,hue(lang),fontBold,1,-2,alpha);
            }
            double s=lerp1(before.empty()?0.:1.,after.empty()?0.:1.,k);
            line({left,top+35},{left+1018,top+35},mist,.13*s,9);
            line({left,top+35},{left+amount,top+35},c,s,12);
            dot({left+amount,top+35},11,paper,s);
            glow({left+amount,top+35},37,c,.25*s);
        }
        caption("Share of yearly credits",785,929,mist,0,1,21);
        opacity=1;
    }
    void streams(){
        if(t<32||t>=42)return;
        opacity=gate(32,42,t,.49);
        string keys[]={"Julia","Python","Ruby","TeX","Swift","Other"};
        double p=ease(32.22,37.87,t);
        auto cuts=[&](int i,int key){
            if(key==6)return 1.;
            double r=0;
            for(int j=0;j<key;j++)r+=share(i,keys[j]);
            return min(1.,r);
        };
        auto pos=[&](double u,int k)->V{
            int i=min(8,int(u));
            double f=smooth(i,i+1,u);
            return {123+184*u,423+394*lerp1(cuts(i,k),cuts(i+1,k),f)};
        };
        text("Julia’s share",97,257,100,paper,fontBold,0,-5);
        text(pct(share(highJulia,"Julia"))+" in "+yr(highJulia),107,345,58,mint,fontItalic,0,-2);
        text(pct(share(9,"Julia"))+" in 2026",1818,345,58,mint,fontItalic,1,-2,ease(35,36.4,t));
        for(int j=0;j<6;j++){
            Color c=hue(keys[j]);
            CGContextSetShouldAntialias(g,false);
            for(int l=0;l<360*p;l++){
                double a=l/40., b=min(9.,(l+1.023)/40.);
                poly({pos(a,j),pos(b,j),pos(b,j+1),pos(a,j+1)},c*(.8+.14*sin(l*.025-.64*t+j)));
            }
            CGContextSetShouldAntialias(g,true);
            double x=113+290*j;
            dot({x,925},8,c);
            text(keys[j],x+24,936,32,paper,fontRegular,0,-.6);
        }
        for(int i=0;i<N;i++) {
            V a=pos(i,0);
            line(a,pos(i,6),ink,.3,1.7);
            text(yr(i),a.x,866,29,paper,mono,.5,0,.4+.6*smooth(i-.2,i+.1,p*9));
        }
        if(p<.998)line(pos(p*9,0),pos(p*9,6),paper,.93,4);
        caption("Repository primary language",1816,203,mist,1);
        opacity=1;
    }
    void files(){
        if(t<42||t>=54)return;
        opacity=gate(42,54,t,.5);
        int columns=2;
        int n=codes.size();
        int per=(n+columns-1)/columns;
        double step=min(54.,528./max(1,per));
        double h=min(31.,step*.76);
        double swap=smooth(48.05,48.65,t);
        text(num(n),94,261-25*swap,116,mint,fontBold,0,-6,1-swap);
        text("code languages & tools",270,255-25*swap,77,paper,fontBold,0,-3.5,1-swap);
        text("In files I changed",1812,248-25*swap,46,blue,fontItalic,1,-1,1-swap);
        auto top=ordered(y[9].touches);
        text("2026 file changes",98,243+28*(1-swap),62,paper,fontBold,0,-2.6,swap);
        for(int j=0;j<min(3,(int)top.size());++j){
            double x=842+398*j;
            text(top[j],x,204,37,hue(top[j]),fontRegular,.5,-1,swap);
            text(num(at(y[9].touches,top[j])),x,275,68,paper,fontBold,.5,-3,swap);
        }
        for(int c=0;c<columns;c++){
            double left=101+895*c;
            for(int j=0;j<N;j++)
                text("’"+yr(j).substr(2),left+306+j*54,338,25,mist,mono,.5);
            for(int k=0;k<per;k++){
                int index=c*per+k;
                if(index>=n)continue;
                string lang=codes[index];
                double yy=385+k*step;
                double alpha=ease(42.15+index*.036,42.84+index*.036,t);
                text(lang,left,yy,min(h,442./lang.size()),paper,fontRegular,0,-.5,alpha);
                int most=1;
                for(auto& y0:y)most=max(most,at(y0.touches,lang));
                for(int j=0;j<N;j++){
                    int v=at(y[j].touches,lang);
                    V point={left+306+j*54,yy-.32*h};
                    dot(point,1.9,mist,.37*alpha);
                    if(!v)continue;
                    double k=ease(42.65+j*.47,43.85+j*.47,t);
                    double r=min(16.,.39*step)*(.36+.64*sqrt(v/double(most)));
                    dot(point,r*k,hue(lang),.93*alpha);
                    if(k<1&&k>0)ring(point,r*k+7,mint,1-k);
                }
            }
        }
        text("Each dot marks a year of edits. Size shows file changes relative to that language’s peak.",103,940,29,mist,fontRegular,0,-.15);
        opacity=1;
    }
    void leaders(){
        if(t<54||t>=64)return;
        opacity=gate(54,64,t,.49);
        text("Where I contributed most",96,244,88,paper,fontBold,0,-4);
        caption("Repository",338,325,mint);
        caption("Owning organization",1100,325,purple);
        caption("Year",103,325,mist);
        int topR=1,topO=1;
        for(auto& item:y){topR=max(topR,item.rs);topO=max(topO,item.os);}
        for(int i=0;i<N;++i) {
            double row=383+54.2*i;
            double alpha=ease(54.25+i*.31,55.32+i*.31,t);
            text(yr(i),102,row,32,i==9?gold:paper,mono,0,0,alpha);
            auto bar=[&](string label,int n,int maxN,double x,Color c){
                text(label,x,row,29,paper,mono,0,-.5,alpha);
                if(!n)return;
                double end=x+202+345*n*alpha/maxN;
                rect(x+202,row-18,345,12,c,.08*alpha);
                rect(x+202,row-18,end-x-202,12,c,.96*alpha);
                dot({end,row-12},7,c,alpha);
                text(num(n),x+677,row,35,c,fontBold,1,-.75,alpha);
            };
            bar(y[i].repo,y[i].rs,topR,338,mint);
            bar(y[i].org,y[i].os,topO,1100,purple);
        }
        text("Credited commits, pull requests, issues and reviews. Names are masked.",101,945,30,mist,fontRegular,0,-.3);
        opacity=1;
    }
    void partners(){
        if(t<64||t>=72)return;
        opacity=gate(64,72,t,.45);
        text("Who joined my PRs?",93,242,92,paper,fontBold,0,-4);
        text("Accounts that reviewed or commented the year I opened the PR, excluding bots",99,311,36,mist,fontRegular,0,-.7);
        int maxN=max(1,y[highPartner].people);
        vector<V> curve;
        for(int i=0;i<N;i++){
            double s=ease(64.3+i*.36,65.58+i*.36,t);
            V pos={149+i*179.,751.-303.*s*y[i].people/maxN};
            curve.push_back(pos);
            if(i){
                vector<V> segment;
                for(int k=0;k<=42;k++){
                    double k0=k/42.;
                    segment.push_back({pos.x-179+179*k0,lerp1(curve[i-1].y,pos.y,smooth(0,1,k0))});
                }
                path(segment,mint,s*.13,15);path(segment,mint,s*.83,3.4);
            }
            line({pos.x,782},pos,mist,.2*s);
            Color c=i==highPartner?gold:mint;
            dot(pos,9,c,s);
            glow(pos,56,c,.26*s);
            text(num(y[i].people),pos.x,pos.y-32,47,c,fontBold,.5,-2,s);
            text(yr(i),pos.x,849,31,paper,mono,.5);
        }
        text(num(y[highPartner].people)+" accounts in "+yr(highPartner)+"   ·   "+
             num(y[9].people)+" in 2026",960,939,41,paper,fontItalic,.5,-.8,ease(68,68.65,t));
        opacity=1;
    }
    void current(){
        if(t<72||t>=82)return;
        opacity=gate(72,82,t,.5);
        auto& e=y[9];
        text(yr(9),88,319,158,paper,fontBold,0,-9);
        text("in focus",515,315,105,mint,fontItalic,0,-5);
        string topics[]={"Top repository","Top organization","Top PR partner"};
        string ids[]={e.repo,e.org,e.person};
        int counts[]={e.rs,e.os,e.ps};
        Color c[]={mint,purple,gold};
        int denoms[]={e.repos,e.orgs,e.people};
        string units[]={"repositories","organizations","accounts"};
        for(int j=0;j<3;j++){
            double x=367+590*j;
            double s=ease(72.34+j*.82,73.69+j*.82,t);
            V center={x,598};
            for(int k=0;k<112;k++){
                double arc=tau*.75*k/111.+.75*pi;
                V u=polar(arc);
                double r=164+6*sin(k*.24+t*3);
                line(center+u*r,center+u*(r+15+6*cos(arc*13+2*t)),c[j],s*(k<111*s?1:.1),3.3);
            }
            text(num(counts[j]),x,610,104,c[j],fontBold,.5,-5,s);
            text(j==2?"shared PRs":"credits",x,675,37,paper,fontItalic,.5,-1,s);
            caption(topics[j],x,380,mist,.5,s,23);
            text(ids[j]+(j==2&&e.ties>1?" (tie)":""),x,806,42,paper,mono,.5,-1,s);
            text("of "+num(denoms[j])+" "+units[j],x,862,33,mist,fontRegular,.5,-.4,s);
        }
        text("One shared PR per account, even with multiple reviews or comments.",960,943,30,mist,fontRegular,.5,-.2);
        opacity=1;
    }
    // Measure the actual glyphs. A private name is never truncated or printed to the log.
    void fitted(const string &label,double x,double y,double maxWidth,double size,Color c,
                double alpha=1,double align=0,const char *face=fontRegular) {
        double actual=text(label,0,0,size,c,face,0,-.36,0);
        if(actual>maxWidth)size=floor(size*maxWidth/(actual+1));
        if(size<22)throw runtime_error("Private label needs a wider layout");
        if(text(label,x,y,size,c,face,align,-.36,alpha)>maxWidth+1)
            throw runtime_error("A label would exceed its column");
    }
    void namedProjects() {
        if(t<54||t>=64)return;
        opacity=gate(54,64,t,.45);
        text("My busiest projects",96,231,82,paper,fontBold,0,-3.9);
        caption("Year",102,308,mist,0,1,21);
        caption(profile?"Public repository":"Repository",244,308,mint,0,1,22);
        caption("Organization",886,308,purple,0,1,22);
        caption("Private repository",1327,308,blue,0,1,22);
        for(int i=0;i<=N;++i) {
            double row=364+49*i+(i==N?22:0);
            double a=ease(54.06+.127*i,54.86+.127*i,t);
            bool all=i==N;
            if(all)line({101,row-45},{1816,row-45},mist,.5*a,1.5);
            text(all?"Total":yr(i),102,row,all?29:30,all?gold:mist,mono,0,-1,a);
            auto cell=[&](const string& label,int value,double x,double end,Color c) {
                fitted(label,x,row,end-x-94,all?28:29,paper,a);
                if(value)text(num(value),end,row,30,c,fontBold,1,-1,a);
            };
            auto &r=namesByYear[i];
            cell(r.repo,r.repoScore,244,826,mint);
            cell(r.org,r.orgScore,886,1268,purple);
            cell(r.privateRepo,r.privateScore,1327,1817,blue);
        }
        text("First two columns count profile credits. Private projects count non-merge commits.",103,945,29,mist,fontRegular,0,-.2);
        opacity=1;
    }
    void namedPartners(){
        if(t<64||t>=72)return;
        opacity=gate(64,72,t,.44);
        text("Who joined my PRs?",96,231,83,paper,fontBold,0,-4);
        caption("Year",104,312,mist,0,1,22);
        caption(profile?"PR partner · alias":"Most shared PRs",253,312,gold,0,1,22);
        caption("Participating accounts",958,312,mint,0,1,22);
        int maxN=max(1,y[highPartner].people);
        for(int i=0;i<=N;i++) {
            double a=ease(64.08+.123*i,64.87+.123*i,t);
            auto &r=namesByYear[i];
            double row=367+48.5*i+(i==N?22:0);
            if(i==N)line({101,row-46},{855,row-46},mist,.55*a);
            text(i==N?"Total":yr(i),104,row,30,i==N?gold:mist,mono,0,-1,a);
            fitted(r.partner,253,row,498,31,paper,a);
            if(r.partnerScore)text(num(r.partnerScore),852,row,32,gold,fontBold,1,-1,a);
        }
        V last{};
        for(int i=0;i<N;i++){
            double a=ease(64.33+.245*i,65.37+.245*i,t);
            V p={974+i*90.,778-335.*a*y[i].people/maxN};
            if(i){
                vector<V> segment;
                for(int k=0;k<=36;k++){
                    double f=k/36.;
                    segment.push_back({lerp1(last.x,p.x,f),lerp1(last.y,p.y,smooth(0,1,f))});
                }
                path(segment,mint,.14*a,14);path(segment,mint,.9*a,3);
            }
            last=p;
            line({p.x,799},p,mist,.2*a);
            dot(p,8,mint,a);glow(p,46,mint,.22*a);
            text(num(y[i].people),p.x,p.y-27,33,paper,fontBold,.5,-1,a);
            text("’"+yr(i).substr(2),p.x,854,28,mist,mono,.5);
        }
        text("One credit per PR I opened that year and the account reviewed or commented on that year. Bots excluded.",
             102,946,28,mist,fontRegular,0,-.24);
        opacity=1;
    }
    void namedCurrent(){
        if(t<72||t>=78)return;
        opacity=gate(72,78,t,.43);
        auto &r=namesByYear[9];
        text("2026",92,295,140,paper,fontBold,0,-7);
        text("in focus",475,290,96,mint,fontItalic,0,-4);
        string labels[]={"Repository","Organization","Private repo","PR partner"};
        string values[]={r.repo,r.org,r.privateRepo,r.partner};
        string units[]={"credits","credits","commits","shared PRs"};
        int scores[]={r.repoScore,r.orgScore,r.privateScore,r.partnerScore};
        Color cols[]={mint,purple,blue,gold};
        for(int j=0;j<4;j++){
            double x=298+j*441;
            double s=ease(72.04+.265*j,73.12+.265*j,t);
            caption(labels[j],x,394,cols[j],.5,s,24);
            V center={x,596};
            for(int k=0;k<112;k++){
                double angle=tau*.75*k/111.+.75*pi;
                V u=polar(angle);
                double radius=145+5*sin(k*.24+3*t);
                line(center+u*radius,center+u*(radius+14+6*cos(angle*13+2*t)),
                     cols[j],s*(k<111*s?1:.08),3.2);
            }
            text(num(scores[j]),x,614,86,cols[j],fontBold,.5,-4,s);
            text(units[j],x,669,33,paper,fontItalic,.5,-1,s);
            auto slash=values[j].find('/');
            if((j==0||j==2)&&slash!=string::npos){
                fitted(values[j].substr(0,slash+1),x,813,398,30,mist,s,.5);
                fitted(values[j].substr(slash+1),x,863,401,37,paper,s,.5,fontBold);
            }else fitted(values[j],x,838,397,38,paper,s,.5,fontBold);
        }
        opacity=1;
    }
    void signatures(){
        if(t<78||t>=85.5)return;
        opacity=gate(78,85.5,t,.4);
        text("AI credits in my commits",96,241,86,paper,fontBold,0,-4);
        double enter=ease(78.05,79.05,t);
        caption("2017 – 2026",104,367,mist);
        double w=text(num(int(round(enter*signedCount))),93,599,224,mint,fontBold,0,-11,enter);
        text("of "+num(ownCount),127+w,591,53,paper,fontRegular,0,-1,enter);
        text("commits credit an AI tool",104,673,42,paper,fontItalic,0,-1,enter);
        line({848,329},{848,693},mist,.22,2);
        Color palette[]={mint,purple,blue};
        for(int i=0;i<3;++i){
            auto &c=credits[i];
            int count=stoi(c.at(3));
            double a=ease(78.12+.24*i,79.08+.24*i,t),base=382+i*130;
            text(c.at(0),930,base,48,paper,fontBold,0,-1.4,a);
            text(c.at(2)+"   /   "+c.at(1),930,base+47,30,mist,fontRegular,0,-.2,a);
            text(num(count),1816,base+21,70,palette[i],fontBold,1,-2,a);
            for(int j=0;j<count;++j)
                rect(1395+j*11,base-25,7,43,palette[i],a*ease(0,1,a*count-j));
        }
        double a=ease(79.05,79.85,t);
        line({102,755},{1816,755},mist,.35*a,2);
        text("2026",102,865,64,gold,fontBold,0,-2,a);
        text(num(signedYear)+" of "+num(ownYear)+" commits",409,862,52,paper,fontRegular,0,-1,a);
        text(rate,1817,868,81,gold,fontBold,1,-3,a);
        text("Only explicit credits on commits I authored are counted. Uncredited assistance is invisible here.",
             103,946,29,mist,fontRegular,0,-.2,a);
        opacity=1;
    }
    void aiReviews(){
        if(t<78||t>=84)return;
        opacity=gate(78,84,t,.38);
        text("AI reviews on my PRs",94,246,85,paper,fontBold,0,-3.9);
        caption("Reviewed PRs",101,362,mist);
        caption("Copilot",511,362,mint);
        caption("CodeRabbit",834,362,purple);
        caption("Combined reach",1240,362,gold);
        for(int i=0;i<2;i++){
            auto &r=reviews[8+i];
            double a=ease(78.14+i*.32,79.05+i*.32,t),base=510+201*i;
            text(yr(8+i),101,base,75,paper,fontBold,0,-3,a);
            text(num(r.copilot),511,base,78,mint,fontBold,0,-3,a);
            text(num(r.rabbit),834,base,78,purple,fontBold,0,-3,a);
            string interval=num(r.lower)+(r.lower==r.upper?"":"–"+num(r.upper));
            double w=text(interval,1240,base,78,gold,fontBold,0,-3,a);
            text("of "+num(r.prs),1262+w,base,43,paper,fontRegular,0,-1,a);
            if(r.prs){
                double ratio=1679./r.prs*a;
                rect(103,base+45,1679,9,mist,.16*a);
                rect(103,base+45,ratio*r.lower,9,mint,a);
                rect(103+ratio*r.lower,base+45,ratio*(r.upper-r.lower),9,purple,a);
            }
        }
        text("The tools may have reviewed the same PR. Reviews do not measure AI-written code.",
             103,891,33,mist,fontRegular,0,-.4);
        opacity=1;
    }
    void closing(){
        double start=profile?85.5:named?84:82;
        if(t<start)return;
        opacity=gate(start,89.97,t,.63);
        auto top=ordered(y[9].langs);
        string lead=top.front();
        int since=9;
        while(since>0&&ordered(y[since-1].langs).front()==lead)--since;
        // Each of the four helices corresponds to one leading repository language.
        for(int k=3;k>=0;k--){
            double R=114+239*sqrt(share(9,top[k]));
            Color c=hue(top[k]);
            for(int j=0;j<177;j++) {
                double u=tau*j/177.+.45*t+k;
                double theta=.37*k-.83+.22*sin(t*.47);
                V point=V{1399,502}+polar(theta,1.32*R*cos(u))+polar(theta+pi/2,R*.61*sin(u));
                dot(point,3.4+1.7*sin(u),c,.62+.34*sin(u));
            }
        }
        caption("Leading repository language",106,279,mist);
        text(lead,92,483,179,mint,fontItalic,0,-7);
        text("since "+yr(since)+".",93,623,127,paper,fontBold,0,-6);
        text("Also in the 2026 top four",106,766,38,mist,fontRegular,0,-.7);
        double x=105;
        for(int j=1;j<=3;j++) {
            double w=text(top[j],x,852,60,hue(top[j]),fontBold,0,-2.5);
            x+=w+39;
        }
        opacity=1;
    }
    void draw(int n){
        t=n/double(FPS);
        begin();
        for(int yy=180;yy<962;yy+=90)for(int x=60;x<W;x+=90)dot({double(x),double(yy)},1.1,mist,.11);
        opening();activity();race();streams();files();
        if(named){namedProjects();namedPartners();namedCurrent();if(profile)signatures();else aiReviews();}
        else {leaders();partners();current();}
        closing();frame();
    }
};

int main(int argc,char**argv){
    if(argc!=2 && !(argc==3 && (string(argv[2])=="--private" || string(argv[2])=="--profile")))return 1;
    try{
        Decade film(argv[1],argc==3,argc==3 && string(argv[2])=="--profile");
        for(int n=0;n<FPS*90;n++){
            film.draw(n);
            if(fwrite(film.pixels.data(),1,film.pixels.size(),stdout)!=film.pixels.size())return 2;
        }
    }catch(const exception &e){cerr<<e.what()<<"\n";return 1;}
}
