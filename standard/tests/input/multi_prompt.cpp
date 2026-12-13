#include <vix/Input.hpp>
#include <vix/Print.hpp>
#include <string>
#include <chrono>
#include <atomic>
#include <cassert>
#include <cstdio>
#include <future>
#include <thread>
#include <unistd.h>
vix::Result<int> read_other(FILE*);
int main(){FILE*f=std::tmpfile();assert(f);for(int i=0;i<10000;i++)std::fputs("1 ",f);std::rewind(f);std::atomic<int> count{0},bad{0};auto work=[&](bool other){for(;;){auto x=other?read_other(f):vix::input_detail::Reader(f).integer<int>();if(!x){if(x.error().identity()!=vix::input_error::end_of_input)bad++;break;}if(x.value()!=1)bad++;count++;}};std::thread a(work,true),b(work,false);a.join();b.join();assert(count==10000&&bad==0);std::fclose(f);
int input_pipe[2],prompt_pipe[2];assert(pipe(input_pipe)==0&&pipe(prompt_pipe)==0);FILE* in=fdopen(input_pipe[0],"r");FILE* out=fdopen(prompt_pipe[1],"w");assert(in&&out);std::promise<void> done;auto future=done.get_future();std::thread reader([&]{vix::input_detail::Reader r(in,out);auto x=r.line("Name: ", true);assert(x&&x.value()=="abc");done.set_value();});char prompt[6];assert(read(prompt_pipe[0],prompt,6)==6);assert(std::string(prompt,6)=="Name: ");auto printed=std::async(std::launch::async,[]{return vix::print("Print progress");});assert(printed.wait_for(std::chrono::seconds(2))==std::future_status::ready&&printed.get());assert(write(input_pipe[1],"abc\n",4)==4);assert(future.wait_for(std::chrono::seconds(2))==std::future_status::ready);reader.join();std::fclose(in);std::fclose(out);close(input_pipe[1]);close(prompt_pipe[0]);}
