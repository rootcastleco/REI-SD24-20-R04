#include <vector>
#include <queue>
#include <cmath>
#include <cstdint>
#include <algorithm>
struct Q{float f,g;int i;bool operator<(Q const&o)const{return f>o.f;}};
extern "C" int route_tree(int W,int H,int L,const uint8_t* blocked,const uint8_t* vias,const uint8_t* goals,const float* heuristic,const int* starts,int ns,int* path,int maxpath,float viaCost){
 int S=W*H,N=S*L;std::vector<float>d(N,1e20);std::vector<int>prev(N,-1);std::priority_queue<Q>q;
 for(int j=0;j<ns;j++){int i=starts[j];if(!blocked[i]){d[i]=0;q.push({heuristic[i%S],0,i});}}
 int dx[8]={1,-1,0,0,1,1,-1,-1},dy[8]={0,0,1,-1,1,-1,1,-1},end=-1;
 while(!q.empty()){
 auto t=q.top();q.pop();int i=t.i;if(t.g>d[i]+.00001)continue;if(goals[i]){end=i;break;}int l=i/S,x=i%W,y=(i%S)/W;
 for(int k=0;k<8;k++){int nx=x+dx[k],ny=y+dy[k];if(nx<0||nx>=W||ny<0||ny>=H)continue;int j=l*S+ny*W+nx;if(blocked[j])continue;if(k>=4&&(blocked[l*S+y*W+nx]||blocked[l*S+ny*W+x]))continue;float g=t.g+(k<4?1:1.41421356f)+.025f*(l==0?(dy[k]!=0):(dx[k]!=0));if(g<d[j]){d[j]=g;prev[j]=i;q.push({g+heuristic[j%S],g,j});}}
 if(vias[i%S])for(int nl=0;nl<L;nl++)if(nl!=l){int j=nl*S+i%S;if(blocked[j])continue;float g=t.g+viaCost;if(g<d[j]){d[j]=g;prev[j]=i;q.push({g+heuristic[j%S],g,j});}}
 }
 if(end<0)return 0;std::vector<int>p;for(int i=end;i>=0;i=prev[i])p.push_back(i);if((int)p.size()>maxpath)return -1;std::reverse(p.begin(),p.end());std::copy(p.begin(),p.end(),path);return p.size();
}
