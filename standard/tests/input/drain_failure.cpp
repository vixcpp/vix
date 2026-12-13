#include <vix/Input.hpp>
#include <cassert>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <string>
struct Source{std::size_t left=1024*1024+100;};
static ssize_t read_bad(void* p,char* out,size_t n){auto& s=*static_cast<Source*>(p);if(s.left==0){errno=EIO;return -1;}if(n>s.left)n=s.left;std::memset(out,'x',n);s.left-=n;return static_cast<ssize_t>(n);}
int main(){Source s;cookie_io_functions_t io{};io.read=read_bad;FILE*f=fopencookie(&s,"r",io);assert(f);vix::input_detail::Reader r(f);auto x=r.line();assert(!x&&x.error().identity()==vix::input_error::read_failure);std::fclose(f);}
