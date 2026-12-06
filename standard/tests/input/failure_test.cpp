#include <vix/Input.hpp>
#include <cassert>
#include <cerrno>
#include <cstdio>
static ssize_t fail_read(void*,char*,size_t){errno=EIO;return -1;}
int main(){cookie_io_functions_t funcs{};funcs.read=fail_read;FILE* bad=fopencookie(nullptr,"r",funcs);assert(bad);vix::input_detail::Reader r(bad);auto x=r.line();assert(!x&&x.error().identity()==vix::input_error::read_failure);std::fclose(bad);FILE* full=std::fopen("/dev/full","w");assert(full);FILE* good=std::tmpfile();assert(good);vix::input_detail::Reader p(good,full);auto y=p.line("Name: ", true);assert(!y&&y.error().identity()==vix::input_error::prompt_failure);auto empty_prompt=p.line("", true);assert(!empty_prompt&&empty_prompt.error().identity()==vix::input_error::prompt_failure);std::fclose(full);std::fclose(good);}
