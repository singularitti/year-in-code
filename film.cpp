// A one-minute Year in Code. Uses no network, UI, avatars, or repository names.
// Build and encode via movie.py. All timings are in seconds.
#include "canvas.hpp"

struct Day { string date; int count, total, active, month; };
struct Data {
    vector<Day> days;
    vector<pair<string,int>> languages;
    map<string,int> stats;
    int N=0, best=0, longest=0, first=0, weekday=0;
    string year, span;
    int get(string key) const {return stats.at(key);}
    template<class Fn> void read(string path, Fn fn) {
        ifstream file(path);
        if(!file) throw runtime_error("Missing movie input");
        string row; getline(file,row);
        while(getline(file,row)){
            size_t comma=row.rfind(',');
            fn(row.substr(0,comma),stoi(row.substr(comma+1)));
        }
    }
    explicit Data(string base) {
        int streak=0, active=0;
        read(base+"/metrics.csv",[&](string key,int n){stats[key]=n;});
        read(base+"/languages.csv",[&](string key,int n){languages.emplace_back(key,n);});
        read(base+"/days.csv",[&](string d,int n){
            N+=n; active+=n>0; streak=n?streak+1:0;
            int m=stoi(d.substr(5,2))-1;
            days.push_back({d,n,N,active,m});
            if(n>days[best].count) best=days.size()-1;
            if(streak>longest) {longest=streak;first=days.size()-longest;}
        });
        if (days.empty()||N!=get("total")||N<=0||languages.empty())
            throw runtime_error("Invalid movie input");
        year=days.front().date.substr(0,4);
        span="Jan 1 – "+dayname(days.back().date);
        int y=stoi(year)-1; weekday=(y+y/4-y/100+y/400+1)%7;
    }
};
struct Particle { V p; double radius,depth; Color color; double a; };
struct Film: Canvas {
    const Data &d;
    vector<V> endShape;
    explicit Film(const Data& data):d(data){makeEndShape();}
    double t=0;
    void paint(vector<Particle>& particles) {
        sort(particles.begin(),particles.end(),[](auto& a,auto& b){return a.depth<b.depth;});
        for(auto& q:particles) dot(q.p,q.radius,q.color,q.a);
    }
    void chrome() {
        const double times[]={0,6,16,22,30,36,44,54,60};
        const string chapters[]={"My year in code","Daily activity","Highlights","Contribution mix",
                                 "Collaboration","Project history","Languages","My year in code"};
        int j=0;
        while(j<7 && t>=times[j+1])++j;
        double a=gate(-.55,59.95,t,.8);
        opacity=a;
        // A hand-drawn graph motif and a running chapter index.
        V p={103,81};
        line(p+V{0,-13},p+V{0,14},mint,1,3.8);
        path({p+V{0,10},p+V{19,-4},p+V{19,-12}},mint,1,3.8);
        for(auto o:{V{0,-14},V{0,14},V{19,-13}}){dot(p+o,6.4,mint);dot(p+o,2.7,ink);}
        text("GitHub",145,92,34,paper,fontBold,0,-1.1);
        caption("/",287,91,0x56717E);
        caption(d.year,325,91,mint,0,1,27);
        caption(d.span,1820,91,paper,1);
        double alpha=gate(times[j]-.15,times[j+1]+.1,t,.34);
        caption(pad(j+1),100,1000,mint,0,alpha);
        line({161,990},{209,990},mist,.45);
        caption(chapters[j],236,1000,mist,0,alpha);
        double x=766;
        for (int i=0;i<8;i++){
            double w=(times[i+1]-times[i])*17.7-13;
            rect(x,989,w,3,mist,.21);
            rect(x,989,w*ramp(times[i],times[i+1],t),3,mint);
            x+=w+13;
        }
        opacity=1;
    }
    // A projected, twisting torus knot. Each bead represents one contribution.
    Particle knot(int i, double time) {
        int rows=34;
        double f=(i/rows)/ceil(double(d.N)/rows);
        double b=(i%rows)*tau/rows;
        double u=tau*f + .137*time + .016*cos(3*b+time*.5);
        double v=3*u+.52*time;
        double R=307+115*cos(v), z=158*sin(v), turns=2*u+.19;
        double phi=b+3*u-.34*time;
        double width=(55+25*cos(3*u-.4*time));
        R+=width*cos(phi); z+=width*sin(phi);
        double x=R*cos(turns), y=R*sin(turns);
        double tilt=.53+.42*sin(time*.45-1.2);
        double yy=y*cos(tilt)-z*sin(tilt), zz=y*sin(tilt)+z*cos(tilt);
        double perspective=1450/(1450-zz);
        double zoom=.81+.09*ease(-.4,4,time);
        V p=V{1357,511}+V{x,yy}*(perspective*zoom);
        double dep=sat(.53+zz/760);
        double spectrum=.5+.5*sin(3*u+.5*b+.24*time);
        Color c=mix(mint,blue,smooth(.15,.72,spectrum));
        c=mix(c,purple,smooth(.68,.97,spectrum));
        if(i%rows==0||i%rows==1)c=gold;
        if(i%rows>28)c=mix(mint,paper,.5);
        return {p,(2.45+dep*2.35)*perspective,zz,c,.32+.68*dep};
    }
    // Project a week and weekday onto an oblique 3D lattice.
    V base(int i) {
        double angle=.11+.035*sin((t-6)*.52);
        double x=(int((i+d.weekday)/7)-26)*30.2;
        double y=((i+d.weekday)%7-3)*31.;
        return {960+x+1.17*y,663+y-angle*x};
    }
    V stripe(int i) {
        double n=(double)d.days[i].count;
        return {108+i*1704./max(1,int(d.days.size())-1),842-290*n/d.days[d.best].count};
    }
    void intro() {
        if(t>6.65)return;
        glow({1355,508},684,mint,.085*smooth(6.6,4.7,t));
        vector<Particle> v;
        int i=0;
        for(int day=0;day<(int)d.days.size();day++){
            for(int k=0;k<d.days[day].count;k++,i++) {
                auto q=knot(i,t);
                double entry=ease(-1.5+.68*noise(i),1.18+noise(i),t);
                q.p=mix(V{1350,518}+polar(noise(i+13)*tau,280+132*noise(i+2)),q.p,entry);
                double u=smooth(4.56+.65*noise(i),6.12+.48*noise(i),t);
                V goal=base(day)+V{(noise(i)-.5)*17,(noise(9*i)-.5)*10};
                q.p=mix(q.p,goal,u)+V{0,-180*sin(pi*u)};
                q.a*=entry*(1-smooth(.6,1,u)); v.push_back(q);
            }
        }
        paint(v);
        double show=smooth(5.22,4.61,t);
        opacity=show;
        double enter=ease(-.92,.87,t);
        text("My year",86,449+64*(1-enter),192,paper,fontBold,0,-10,enter);
        double b=ease(-.62,1.23,t);
        text("in",91,655+62*(1-b),192,paper,fontBold,0,-10,b);
        text("code.",291,655+62*(1-b),201,mint,fontItalic,0,-10,b);
        double e=ease(1.25,2.5,t);
        line({103,769},{103+76*e,769},mint,e,3);
        caption("One dot per contribution",209,778,mist,0,e);
        opacity=1;
    }
    Color heat(int n) {
        double k=sqrt(n/double(d.days[d.best].count));
        if(n==0)return 0x253640;
        return k<.68?mix(0x1A6365,mint,k/.68):mix(mint,gold,(k-.68)/.32);
    }
    void calendar() {
        if(t<5.1||t>16.9) return;
        int count=d.days.size();
        double progress=ramp(6.03,14.83,t)*(count-1);
        int current=int(progress);
        double exit=smooth(15.26,16.8,t);
        double appear=gate(5.6,15.9,t,.55);
        opacity=appear;
        const Day &day=d.days[current];
        double adv=text(num(day.total),92,316,158,paper,fontBold,0,-7);
        text("contributions",126+adv,312,53,mint,fontRegular,0,-1.6);
        text(upper(dayname(day.date)),1819,251,57,paper,mono,1,-1);
        text(num(day.active)+(day.active==1?" active day":" active days"),1819,316,39,mist,fontRegular,1,-.5);
        opacity=1;
        V U={12.8,-1.57}, VY={15.,12.75};
        double maxN=d.days[d.best].count;
        double gain=260./maxN;
        // Sweep in date order. Draw all facets back-to-front (far row first).
        for(int row=0;row<7;row++) for(int i=count-1;i>=0;--i) {
            if((i+d.weekday)%7!=row)continue;
            double a=smooth(5.03+i*.002,5.94+i*.002,t);
            int n=d.days[i].count;
            double s=ease(-1.,7.,progress-i);
            if(t>14.83)s=ease(-1.,7.,progress+42*(t-14.83)-i);
            V b=base(i);
            double h=4+(n*gain)*s;
            Color c=mix(0x233740,heat(n),s);
            double scan=sat(1-abs(progress-i)/6.)*gate(6,15.2,t);
            c=mix(c,paper,scan*.8);
            if(exit>0) {
                // Collapse the lattice into the actual daily histogram.
                V dest=stripe(i);
                b=mix(b,{dest.x,842},exit);
                h=lerp1(h,842-dest.y+2,exit);
                c=mix(c,barColor(i),exit);
            }
            V u=mix(U,{1.43,0},exit), v=mix(VY,{0,1.4},exit);
            V p=b-V{0,h};
            poly({b-u+v,b+u+v,p+u+v,p-u+v},c*(.48+.52*exit),a);
            poly({b-u-v,b-u+v,p-u+v,p-u-v},c*.71,a);
            poly({p-u-v,p+u-v,p+u+v,p-u+v},c,a);
            if(scan>.1)glow(p,56,mint,.19*scan);
        }
        for(int m=0;m<12;m++) {
            caption(months[m],149+147.3*m,915,m==day.month?mint:mist,.5,
                    appear*(m>day.month?.48:1),23);
        }
    }
    Color barColor(int i) {
        return i==d.best?coral:(i>=d.first&&i<d.first+d.longest)?mint:0x56808F;
    }
    void highlights() {
        if(t<15.8||t>22.5)return;
        int last=d.first+d.longest-1;
        V start=stripe(d.first), end=stripe(last), peak=stripe(d.best);
        double a=gate(15.88,21.42,t,.52);
        double b=gate(17.65,21.42,t,.52);
        if(t>=16.8) {
            for(int i=0;i<(int)d.days.size();i++) {
                V q=stripe(i);
                double h=smooth(22.24-.0008*i,21.34-.0008*i,t);
                rect(q.x-1.43,842-h*(842-q.y)-1.4,2.86,(842-q.y)*h+2.8,barColor(i),h);
            }
        }
        opacity=a;
        caption("Longest streak",106,236,mint);
        double w=text(num(d.longest),94,411+24*(1-a),182,paper,fontBold,0,-9);
        text("days",w+129,409,74,paper,fontItalic,0,-3);
        text(dayname(d.days[d.first].date)+" – "+dayname(d.days[last].date),105,489,43,mist,fontRegular,0,-1);
        line({start.x,870},{end.x,870},mint,1,4);
        dot({start.x,870},6,mint); dot({end.x,870},6,mint);
        opacity=b;
        caption("Busiest day",1012,236,coral);
        w=text(num(d.days[d.best].count),1001,411+24*(1-b),182,paper,fontBold,0,-9);
        text("contributions",1036+w,409,68,paper,fontItalic,0,-3);
        text(dayname(d.days[d.best].date),1012,489,43,mist,fontRegular,0,-1);
        path({peak,peak+V{39,-40},{884,peak.y-40},{970,427}},coral,.7,1.8);
        dot(peak,8,coral);ring(peak,12+20*fmod(t,1.),coral,1-fmod(t,1.),2);
        opacity=a;
        for(int m=0;m<12;m++)caption(months[m],149+147.3*m,930,mist,.5,1,21);
        opacity=1;
    }
    void mixScene() {
        if(t<21||t>=30.9)return;
        const Color colors[]={mint,purple,coral,blue,gold,paper,mist};
        string names[]={"Commits","Restricted contributions","Pull requests opened","Issues opened","New repositories","Reviews credited","Other contributions"};
        string keys[]={"commits","restricted","pull_requests","issues","repositories","review_credit","other_contributions"};
        double a=gate(22.65,29.58,t,.54);
        opacity=a;
        text(num(d.N),1008,290,125,paper,fontBold,0,-6);
        text("contributions",1009,363,60,mint,fontItalic,0,-2);
        opacity=1;
        int cols=round(sqrt(d.N*1.09)),rows=(d.N+cols-1)/cols;
        double step=min(777./cols,714./rows);
        int i=0;
        int groups=d.get("other_contributions")?7:6;
        for(int j=0;j<groups;++j){
            double start=22.92+.22*j;
            int n=d.get(keys[j]);
            double alpha=gate(start,29.45,t,.46);
            opacity=alpha;
            double y=469+j*410./(groups-1)+15*(1-alpha);
            line({1013,y+25},{1816,y+25},mist,.19);
            dot({1023,y-13},9,colors[j]);
            if (j==5&&n==1) names[j]="Review credited";
            text(names[j],1057,y,38,paper,fontRegular,0,-.9);
            text(num(n),1817,y,46,colors[j],fontBold,1,-1.4);
            opacity=1;
            for(int k=0;k<n;k++,i++) {
                V goal={110+(i%cols)*step,196+(i/cols)*step};
                double rnd=noise(i+175);
                double u=ease(21.34+.33*rnd+i*.0001,22.85+.78*rnd+.00033*i,t);
                double s=smooth(28.82+.47*rnd+.00017*i,30.27+.39*rnd,t);
                V p=mix(stripe(int(i*(d.days.size()-1.)/d.N)),goal,u);
                p.y-=sin(pi*u)*min(240*rnd,(goal.y-146)*.8);
                p=mix(p,{1920*rnd,620+90*sin(5*rnd+2*t)+20*j},s);
                double lit=.5+.5*cos(.24*(i%cols)-t*3.1+.055*(i/cols));
                double r=step*(.315+.038*lit);
                dot(p,r,colors[j],u*(1-.15*lit)*(1-s));
                if(j==5 && n==1 && t>24.6 && t<29) {
                    double q=fmod(t-24.6,1.55)/1.55;
                    ring(p,10+33*q,paper,(1-q)*.85,2.1);
                }
            }
        }
    }
    // Separate search metrics do not participate in the contribution sum.
    void collaboration() {
        if(t<29.4||t>36.48) return;
        double a=gate(29.4,36.48,t,.72);
        const Color colors[]={mint,purple,coral};
        auto track=[&](double x,int k) -> V {
            double f=x/W;
            double split=sin(pi*smooth(.08,.44,f))+.86*sin(pi*smooth(.51,.96,f));
            return {x,720+40*sin(t*1.72+f*tau)+split*k*(90+12*cos(t+k))};
        };
        opacity=a;
        for(int k=-1;k<=1;k++) {
            vector<V> pathPts;
            for(int x=-50;x<1980;x+=4) pathPts.push_back(track(x,k));
            path(pathPts,colors[k+1],.065,25);
            path(pathPts,colors[k+1],.16,9);
            path(pathPts,colors[k+1],.8,2.2);
            for(int i=0;i<22;i++){
                double x=fmod(122*i+(t-29)*(175+23*k)+79*k+2200.,2200.)-130;
                V p=track(x,k);
                dot(p,9,ink); ring(p,8,colors[k+1],1,2.5);
                if((i+k)%4==0) {glow(p,50,colors[k+1],.35);dot(p,5,paper);}
            }
        }
        opacity=gate(29.94,35.94,t,.55);
        caption("Searchable issues and pull requests",960,237,mist,.5);
        auto value=[&](string key) {return num(d.get(key))+(d.get(key+"_missing")?"+":"");};
        string values[]={value("merged"),value("reviews"),value("comments")};
        string labels[]={"My PRs merged","Reviews submitted","Comments posted"};
        for(int k=0;k<3;k++){
            double appear=ease(29.72+.56*k,30.72+.56*k,t);
            double x=380+k*580;
            text(values[k],x,444+(1-appear)*51,157,colors[k],fontBold,.5,-7,appear);
            text(labels[k],x,510,40,paper,fontRegular,.5,-1,appear);
        }
        int credits=d.get("review_credit");
        text("My profile calendar counted "+num(credits)+(credits==1?" review.":" reviews."),
             960,922,33,mist,fontRegular,.5,-.2);
        opacity=1;
    }
    void scope() {
        if(t<35.42||t>44.55)return;
        double a=gate(35.95,44.04,t,.58), sw=smooth(39.27,40.53,t);
        opacity=a;
        V c={1350,533};
        glow(c,573,mix(mint,purple,sw),.13);
        vector<Particle> v;
        const Color colors[]={mint,blue,coral};
        // Three orbital planes fold into a cylindrical lattice.
        int total=d.get("org_contributions");
        int n=d.get("private_branch_commits");
        for(int i=0;i<max(n,total);i++) {
            double u=(i/3)*tau/max(1.,ceil(total/3.))+.47*t;
            double theta=(i%3)*tau/3+.21*t;
            V r=polar(theta);
            V q=c+r*(388*cos(u))+V{-r.y,r.x}*(143*sin(u));
            double z=sin(u)*.5+.5;
            int row=i/34;
            double angle=i%34*tau/34+.93*t+.05*row;
            double h=row/max(1.,ceil(n/34.)-1);
            double radius=351*(.89+.1*sin(pi*h));
            V crystal=c+V{radius*cos(angle),radius*.37*sin(angle)+534*(h-.5)};
            V pos=mix(q,crystal,sw);
            double life=i<min(n,total)?1:(i<total?1-sw:sw);
            double depth=lerp1(z,.5+.5*sin(angle),sw);
            Color col=mix(colors[i%3],mix(blue,purple,h),sw);
            v.push_back({pos,(3.8+4.3*depth)*(1-.34*sw),depth,col,life*(.35+.65*depth)});
        }
        paint(v);
        if(sw<1){
            for(int i=0;i<3;i++){
                double theta=i*tau/3+.21*t;
                V l=c+polar(theta,388);
                glow(l,90,colors[i],.4*(1-sw));dot(l,15,colors[i],1-sw);
            }
        }
        // A repository can be both private and organization-owned.
        for(int j=0;j<2;j++) {
            double f=j?smooth(39.96,40.46,t):smooth(39.91,39.43,t);
            if(f<=0)continue;
            opacity=f*a;
            int b=j?d.get("private_branches_active"):d.get("active_orgs");
            Color hue=j?purple:mint;
            double y=j?40*(1-sw):-40*sw;
            caption(j?"Default branch history":"Organization activity",105,284+y,hue);
            text(num(j?n:total),89,507+y,227,paper,fontBold,0,-12);
            text(j?"commits":"contributions",97,619+y,97,hue,fontItalic,0,-4);
            text("across "+num(b)+(j?" private repositories":" organizations"),104,720+y,54,paper,fontRegular,0,-1.6);
            text(j?"Distinct commits I authored":"Contributions in my current organizations",105,820+y,32,mist,fontRegular,0,-.45);
        }
        opacity=1;
    }
    // Commit credits are grouped by the repository's primary language.
    void languages() {
        if(t<43.55||t>54.22)return;
        double a=gate(44.03,53.53,t,.58);
        opacity=a;
        string lead=d.languages.front().first;
        double in=ease(44.03,44.92,t);
        double heading=min(126.,700./max(1.,.56*lead.size()));
        text(lead,93,430+44*(1-in),heading,mint,fontItalic,0,-4,in);
        text("led the way.",95,558+44*(1-in),112,paper,fontBold,0,-6,in);
        text(num(d.get("commits"))+" credited commits",103,696,44,paper,fontRegular,0,-1);
        text("across "+num(d.get("commit_repos"))+" repositories",103,755,44,paper,fontRegular,0,-1);
        caption("Repository primary language",939,209,mist,0,1,24);
        vector<pair<string,int>> lines;
        int left=d.get("commits");
        for(int k=0;k<min(5,(int)d.languages.size());k++) {
            lines.push_back(d.languages[k]);left-=lines.back().second;
        }
        if(left)lines.emplace_back("Other / unclassified",left);
        const Color cols[]={mint,coral,blue,purple,gold,0x829FAE};
        for(int j=0;j<(int)lines.size();j++) {
            auto [key,n]=lines[j];
            double y=297+j*113, x=942;
            double f=ease(43.91+j*.5,45.22+j*.5,t);
            double len=848.*n/lines.front().second;
            text(key,x,y,40,paper,fontRegular,0,-.9,f);
            text(num(n),1800,y,42,cols[j],fontBold,1,-1,f);
            double s=smooth(52.98+.07*j,54.19,t);
            for(int k=0;k<n;k++){
                double pos=(k+.5)/n;
                double u=pos*len;
                double g=ease(44+j*.5+pos*.79,45.63+j*.49+pos*.9,t);
                double wave=sin(.014*u-2.77*t+j)*4*g;
                V p={x+u,y+39+wave+((k%4)-1.5)*6.5};
                p.y-=60*(1-g);
                dot(p,2.55,cols[j],g*(1-s));
            }
        }
        opacity=1;
    }
    void makeEndShape() {
        // Regularly sample the actual year glyphs. Select exactly N positions
        // even when a font has a different outline on another system.
        CTFontRef f=font(heavy,494);
        CGMutablePathRef path=CGPathCreateMutable();
        double x=0;
        for(char c:d.year) {
            UniChar u=c; CGGlyph glyph=0;
            CTFontGetGlyphsForCharacters(f,&u,&glyph,1);
            CGAffineTransform tr=CGAffineTransformMake(1,0,0,-1,x,0);
            auto outline=CTFontCreatePathForGlyph(f,glyph,&tr);
            CGPathAddPath(path,nullptr,outline); CGPathRelease(outline);
            x+=CTFontGetAdvancesForGlyphs(f,kCTFontOrientationHorizontal,&glyph,nullptr,1)-14;
        }
        CGRect box=CGPathGetBoundingBox(path);
        vector<V> points;
        double step=686./sqrt(d.N);
        do {
            points.clear();
            for(double y=0;y<box.size.height;y+=step*.866)
                for(double u=fmod(round(y/(step*.866)),2)*step*.5;u<box.size.width;u+=step)
                    if(CGPathContainsPoint(path,nullptr,CGPointMake(box.origin.x+u,box.origin.y+y),false))
                        points.push_back({960+u-box.size.width/2,475+y-box.size.height/2});
            step*=.976;
        } while((int)points.size()<d.N);
        CGPathRelease(path);
        for(int i=0;i<d.N;i++)endShape.push_back(points[(size_t)i*points.size()/d.N]);
    }
    void finale() {
        if(t<53.02)return;
        opacity=smooth(59.95,59.,t);
        glow({910,497},862,mint,.072*smooth(53.5,55,t));
        for(int i=0;i<d.N;i++){
            V target=endShape[i];
            double f=noise(i+5);
            double z=target.x/W;
            double u=ease(53.48+.45*f+.25*z,54.84+.52*f+.59*z,t);
            V start={W*noise(3*i+17),500+280*sin(.046*i+1.7*t)};
            V p=mix(start,target,u);
            p.y+=sin(pi*u)*(f-.5)*270+3*sin(p.x*.007+t*2.3);
            Color c=mix(mint,blue,sat(z*1.75-.3));
            c=mix(c,purple,smooth(.55,.87,z));
            double shimmer=pow(sat(.5+.5*cos(.014*p.x-.012*p.y-2.3*t)),5);
            dot(p,245./sqrt(d.N),mix(c,paper,.53*shimmer),u*(.72+.28*f));
        }
        double a=ease(54.25,55.45,t);
        caption("My year in code",960,203,paper,.5,a,31);
        string s=num(d.N)+" contributions   ·   "+num(d.days.back().active)+" active days";
        text(s,960,830+36*(1-a),63,paper,fontBold,.5,-2,a);
        opacity=1;
    }
    void draw(int frame) {
        t=frame/double(FPS);
        begin();
        // Subtle registration marks on a shared, fixed grid.
        for(int y=180;y<960;y+=90) for(int x=60;x<1920;x+=90)
            dot({double(x),double(y)},1.1,mist,.115);
        intro();calendar();highlights();mixScene();collaboration();scope();languages();finale();
        chrome();
    }
};

int main(int argc,char** argv) {
    if(argc!=2) {cerr<<"Expected the inputs directory\n";return 1;}
    try {
        Data d(argv[1]); Film film(d);
        for(int i=0;i<SECONDS*FPS;i++) {
            film.draw(i);
            if(fwrite(film.pixels.data(),1,film.pixels.size(),stdout)!=film.pixels.size())return 2;
        }
    } catch(const exception& e){cerr<<e.what()<<"\n";return 1;}
}
