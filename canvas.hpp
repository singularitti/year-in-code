// Small macOS drawing toolkit. The movie's coordinate system is 1920 x 1080,
// with text positioned by its baseline and positive y pointing down.
#pragma once
#include <CoreGraphics/CoreGraphics.h>
#include <CoreText/CoreText.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <map>
#include <numeric>
#include <string>
#include <vector>

using namespace std;
constexpr double pi = M_PI, tau = pi * 2;
constexpr int W = 1920, H = 1080, FPS = 60, SECONDS = 60;
double sat(double x) { return clamp(x, 0., 1.); }
double lerp1(double a, double b, double k) { return a + (b-a)*k; }
double ramp(double a, double b, double t) { return sat((t-a)/(b-a)); }
double smooth(double a, double b, double t) {
    double x = ramp(a,b,t);
    return x*x*(3-2*x);
}
double ease(double a, double b, double t) { return 1 - pow(1-ramp(a,b,t), 4); }
double gate(double a, double b, double t, double edge=.45) {
    return smooth(a,a+edge,t)*smooth(b,b-edge,t);
}
double noise(uint32_t i) {
    i ^= i >> 16; i *= 0x7feb352d; i ^= i >> 15; i *= 0x846ca68b; i ^= i >> 16;
    return i/4294967296.;
}
struct V {
    double x=0,y=0;
    V operator+(V b) const {return {x+b.x,y+b.y};}
    V operator-(V b) const {return {x-b.x,y-b.y};}
    V operator*(double k) const {return {x*k,y*k};}
};
V polar(double a, double r=1) { return {cos(a)*r,sin(a)*r}; }
V mix(V a, V b, double k) { return a+(b-a)*k; }
struct Color {
    double r,g,b;
    constexpr Color(unsigned n):r((n>>16)/255.),g(((n>>8)&255)/255.),b((n&255)/255.){}
    constexpr Color(double r, double g, double b):r(r),g(g),b(b){}
    Color operator*(double k) const {return {r*k,g*k,b*k};}
    Color operator+(Color o) const {return {r+o.r,g+o.g,b+o.b};}
};
Color mix(Color a, Color b, double t) {return a*(1-t)+b*t;}
constexpr Color paper=0xF3F5EC, mist=0xA4B6BF, mint=0x65F2BF, blue=0x75C5FC,
                purple=0xB09AFD, coral=0xFF936B, gold=0xFFDA81, ink=0x080E15;
const char *fontBold="HelveticaNeue-Bold", *fontRegular="HelveticaNeue",
           *mono="Menlo", *fontItalic="Georgia-Italic", *heavy="Arial-Black";
const string months[]={"Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"};
string upper(string s) {for (auto &c:s) c=toupper((unsigned char)c); return s;}
string num(int n) {
    string a=to_string(n);
    for(int i=(int)a.size()-3;i>0;i-=3) a.insert(i,",");
    return a;
}
string pad(int n) { return (n<10?"0":"")+to_string(n); }
string dayname(string d) { return months[stoi(d.substr(5,2))-1]+" "+to_string(stoi(d.substr(8))); }

struct Canvas {
    CGContextRef g;
    CGColorSpaceRef space=CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    map<pair<string,double>,CTFontRef> fonts;
    vector<uint8_t> pixels, backdrop;
    double opacity=1;
    Canvas():pixels(W*H*4),backdrop(W*H*4) {
        g=CGBitmapContextCreate(pixels.data(),W,H,8,W*4,space,
                               (uint32_t)kCGImageAlphaPremultipliedFirst|(uint32_t)kCGBitmapByteOrder32Little);
        if(!g) throw runtime_error("Could not allocate frame");
        CGContextTranslateCTM(g,0,H); CGContextScaleCTM(g,1,-1);
        CGContextSetLineCap(g,kCGLineCapRound);
        CGContextSetLineJoin(g,kCGLineJoinRound);
        CGContextSetShouldSmoothFonts(g,false);
        for(int y=0;y<H;++y)for(int x=0;x<W;++x) {
            int i=(y*W+x)*4;
            double u=x/double(W), v=y/double(H);
            double halo=exp(-3.5*((u-.69)*(u-.69)+(v-.52)*(v-.52)));
            double grain=(noise(i)-.5)*4;
            backdrop[i]=14+12*halo+grain;
            backdrop[i+1]=10+9*halo+grain;
            backdrop[i+2]=7+4*halo+grain;
            backdrop[i+3]=255;
        }
    }
    ~Canvas(){
        for(auto& [key,font]:fonts) CFRelease(font);
        CGContextRelease(g); CGColorSpaceRelease(space);
    }
    void begin() { copy(backdrop.begin(),backdrop.end(),pixels.begin()); opacity=1; }
    void fill(Color c,double a=1) { CGContextSetRGBFillColor(g,c.r,c.g,c.b,sat(a*opacity)); }
    void rect(double x,double y,double w,double h,Color c,double a=1) {
        if(a<=0) return;
        fill(c,a); CGContextFillRect(g,CGRectMake(x,y,w,h));
    }
    void dot(V p,double r,Color c,double a=1) {
        if(a<=.001||r<.05) return;
        fill(c,a); CGContextFillEllipseInRect(g,CGRectMake(p.x-r,p.y-r,2*r,2*r));
    }
    void poly(initializer_list<V> pts,Color c,double alpha=1) {
        fill(c,alpha); CGContextBeginPath(g);
        auto p=pts.begin(); CGContextMoveToPoint(g,p->x,p->y);
        while(++p!=pts.end()) CGContextAddLineToPoint(g,p->x,p->y);
        CGContextClosePath(g); CGContextFillPath(g);
    }
    void stroke(Color c,double a,double width) {
        CGContextSetRGBStrokeColor(g,c.r,c.g,c.b,sat(opacity*a));
        CGContextSetLineWidth(g,width); CGContextStrokePath(g);
    }
    void line(V p,V q,Color c,double a=1,double width=1.5) {
        CGContextBeginPath(g); CGContextMoveToPoint(g,p.x,p.y);
        CGContextAddLineToPoint(g,q.x,q.y); stroke(c,a,width);
    }
    void path(const vector<V>& pts,Color c,double a,double width=1.5) {
        if(pts.empty()) return;
        CGContextBeginPath(g); CGContextMoveToPoint(g,pts[0].x,pts[0].y);
        for(int i=1;i<(int)pts.size();++i) CGContextAddLineToPoint(g,pts[i].x,pts[i].y);
        stroke(c,a,width);
    }
    void ring(V p,double r,Color c,double alpha=1,double width=2) {
        CGContextBeginPath(g); CGContextAddEllipseInRect(g,CGRectMake(p.x-r,p.y-r,2*r,2*r));
        stroke(c,alpha,width);
    }
    void glow(V p,double r, Color c,double a) {
        if(a<.001) return;
        CGFloat rgba[]={c.r,c.g,c.b,a*opacity,c.r,c.g,c.b,.35*a*opacity,c.r,c.g,c.b,0};
        CGFloat stops[]={0,.44,1};
        auto grad=CGGradientCreateWithColorComponents(space,rgba,stops,3);
        CGPoint ct={p.x,p.y};
        CGContextDrawRadialGradient(g,grad,ct,0,ct,r,kCGGradientDrawsBeforeStartLocation);
        CGGradientRelease(grad);
    }
    CTFontRef font(const char *name,double size) {
        auto& f=fonts[{name,size}];
        if(!f) {
            auto ns=CFStringCreateWithCString(nullptr,name,kCFStringEncodingUTF8);
            f=CTFontCreateWithName(ns,size,nullptr); CFRelease(ns);
        }
        return f;
    }
    // align = 0 (left), .5 (center), 1 (right). Tracking is in pixels.
    double text(string txt,double x,double y,double size,Color c=paper,
                const char *face="HelveticaNeue-Bold",double align=0,double tracking=0,double a=1) {
        auto str=CFStringCreateWithCString(nullptr,txt.c_str(),kCFStringEncodingUTF8);
        auto spacing=CFNumberCreate(nullptr,kCFNumberDoubleType,&tracking);
        const void *keys[]={kCTFontAttributeName,kCTKernAttributeName,kCTForegroundColorFromContextAttributeName};
        const void *values[]={font(face,size),spacing,kCFBooleanTrue};
        auto attrs=CFDictionaryCreate(nullptr,keys,values,3,&kCFTypeDictionaryKeyCallBacks,&kCFTypeDictionaryValueCallBacks);
        auto at=CFAttributedStringCreate(nullptr,str,attrs);
        auto ln=CTLineCreateWithAttributedString(at);
        double w=CTLineGetTypographicBounds(ln,nullptr,nullptr,nullptr);
        if(a*opacity>.001) {
            CGContextSaveGState(g);
            CGContextTranslateCTM(g,x-w*align,y); CGContextScaleCTM(g,1,-1);
            CGContextSetTextMatrix(g,CGAffineTransformIdentity);
            CGContextSetTextPosition(g,0,0); fill(c,a); CTLineDraw(ln,g);
            CGContextRestoreGState(g);
        }
        CFRelease(ln); CFRelease(at); CFRelease(attrs); CFRelease(spacing); CFRelease(str);
        return w;
    }
    void caption(string s,double x,double y,Color c=mist,double align=0,double a=1,double sz=25) {
        text(upper(s),x,y,sz,c,mono,align,2,a);
    }
};
