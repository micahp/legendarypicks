#include <cmath>
#include <cstdio>
#include <algorithm>
using namespace std;
unsigned char tex[2][640*450*3],buf[1920][1080][3];
double sat(double x){return clamp(x,0.,1.);}
double ease(double t){return .5-.5*cos(M_PI*sat(t));}
int main(){
fread(tex[0],1,sizeof tex[0],fopen("front","rb"));fread(tex[1],1,sizeof tex[1],fopen("back","rb"));
for(int f=0;f<240;f++){
double t=f/30.,q=t*M_PI/4,a=M_PI*(ease((t-1.9)/1.4)+ease((t-5.9)/1.4))+.135*sin(2*q),c=cos(a),s=sin(a),b=.073*cos(2*q),d=cos(b),e=sin(b),k=1+.04*sin(2*q);
int j=c<0,w=j?440:444,h=j?632:634;
#pragma omp parallel for
for(int y=0;y<1920;y++)for(int x=0;x<1080;x++){
double X=x-540,Y=y-960+28*sin(2*q),u=X/(c-X*s/2700),v=(Y*(1+u*s/2700)-u*s*e)/(d-Y*e/2700);
double A=u/(448*k),B=v/(640*k),D=hypot(max(0.,abs(A)*448-391),max(0.,abs(B)*640-583))-57;
auto p=buf[y][x];double g=max(0.,1-X*X/480000-Y*Y/1220000);p[0]=3+10*g;p[1]=6+32*g;p[2]=12+63*g;
if(abs(X)<5&&abs(c)<.01&&abs(Y)<635){p[0]=175;p[1]=205;p[2]=245;}
if(D>0)continue;
double U=clamp(((j?-A:A)+1)*.5*(w-1),0.,w-1.001),V=clamp((B+1)*.5*(h-1),0.,h-1.001);
int m=((int)V*w+(int)U)*3;U-=int(U);V-=int(V);
double r=A+B*.55+2*cos(2*q+.3),shine=exp(-r*r*19),edge=max(abs(A),abs(B)*1.02)>.945;
for(int l=0;l<3;l++){auto z=tex[j]+m+l;double col=(z[0]*(1-U)+z[3]*U)*(1-V)+(z[w*3]*(1-U)+z[w*3+3]*U)*V;
p[l]=min(255.,col*(.79+.21*abs(c))+shine*(edge?140:39)+ (edge?30*(1+sin(8*A+6*B+4*q+2*l)):0)+(D>-2?60:0));}
}
fwrite(buf,1,sizeof buf,stdout);
}}
