#ifndef VIX_EXPERIMENTAL_INPUT_HPP
#define VIX_EXPERIMENTAL_INPUT_HPP
#include <vix/Result.hpp>
#include <vix/Print.hpp>
#include <charconv>
#include <cstdio>
#include <limits>
#include <mutex>
#include <string>
#include <string_view>
#include <type_traits>
#include <utility>
#include <system_error>
namespace vix::input_error {
inline constexpr auto end_of_input=ErrorIdentity::define<"vix.input">(1);
inline constexpr auto invalid_syntax=ErrorIdentity::define<"vix.input">(2);
inline constexpr auto numeric_range=ErrorIdentity::define<"vix.input">(3);
inline constexpr auto read_failure=ErrorIdentity::define<"vix.input">(4);
inline constexpr auto prompt_failure=ErrorIdentity::define<"vix.input">(5);
inline constexpr auto resource_limit=ErrorIdentity::define<"vix.input">(6);
}
namespace vix::input_detail {
inline std::mutex& input_mutex(){static std::mutex m;return m;}
inline constexpr std::size_t max_line_bytes=1024*1024;
inline constexpr std::size_t max_float_token_bytes=256;
inline bool space(int c){return c==' '||c=='\t'||c=='\n'||c=='\r'||c=='\v'||c=='\f';}
inline Error make_error(ErrorIdentity id){return Error(id);}
class Reader {
  FILE* in_;
  FILE* out_;
  int get(){return std::fgetc(in_);}
  Result<void> put(int c){if(c!=EOF&&std::ungetc(c,in_)==EOF)return make_error(input_error::read_failure);return Result<void>::success();}
  Result<void> prompt(std::string_view p){if(p.empty())return Result<void>::success();std::lock_guard output_lock(print_detail::stdout_mutex());if(std::fwrite(p.data(),1,p.size(),out_)!=p.size()||std::fflush(out_)!=0||std::ferror(out_))return make_error(input_error::prompt_failure);return Result<void>::success();}
  Result<int> first(){int c;do{c=get();if(c==EOF)return make_error(std::ferror(in_)?input_error::read_failure:input_error::end_of_input);}while(space(c));return c;}
public:
  explicit Reader(FILE* in=stdin,FILE* out=stdout):in_(in),out_(out){}
  Result<std::string> line(std::string_view p={}){
    std::lock_guard lock(input_mutex());auto pr=prompt(p);if(!pr)return pr.error();std::string value;bool limited=false;bool any=false;
    for(;;){int c=get();if(c==EOF){if(std::ferror(in_))return make_error(input_error::read_failure);if(limited)return make_error(input_error::resource_limit);if(!any)return make_error(input_error::end_of_input);return value;}
      if(c=='\n'){if(!value.empty()&&value.back()=='\r')value.pop_back();if(limited)return make_error(input_error::resource_limit);return value;}
      any=true;if(value.size()<max_line_bytes)value.push_back(static_cast<char>(c));else limited=true;
    }
  }
  template<class T> Result<T> integer(std::string_view p={}){
    static_assert(std::is_integral_v<T>&&!std::is_same_v<T,bool>);
    std::lock_guard lock(input_mutex());auto pr=prompt(p);if(!pr)return pr.error();auto start=first();if(!start)return start.error();int c=start.value();bool negative=c=='-',positive=c=='+';if(negative||positive)c=get();using U=std::make_unsigned_t<T>;U value=0;U maximum=static_cast<U>(std::numeric_limits<T>::max());if constexpr(std::is_signed_v<T>)if(negative)maximum=static_cast<U>(maximum+1);bool digit=false,invalid=positive||(negative&&!std::is_signed_v<T>),range=false;
    while(c!=EOF&&!space(c)){if(c>='0'&&c<='9'){digit=true;unsigned d=static_cast<unsigned>(c-'0');if(!range){if(d>maximum||value>(maximum-d)/10)range=true;else value=static_cast<U>(value*10+d);}}else invalid=true;c=get();}
    auto pushed=put(c);if(!pushed)return pushed.error();if(c==EOF&&std::ferror(in_))return make_error(input_error::read_failure);if(!digit||invalid)return make_error(input_error::invalid_syntax);if(range)return make_error(input_error::numeric_range);
    if constexpr(std::is_signed_v<T>){if(negative){if(value==static_cast<U>(std::numeric_limits<T>::max())+1)return std::numeric_limits<T>::min();return static_cast<T>(-static_cast<T>(value));}}return static_cast<T>(value);
  }
  template<class T> Result<T> token(std::string_view p={}){
    std::lock_guard lock(input_mutex());auto pr=prompt(p);if(!pr)return pr.error();auto start=first();if(!start)return start.error();int c=start.value();std::string value;bool limited=false;
    while(c!=EOF&&!space(c)){if(value.size()<max_line_bytes)value.push_back(static_cast<char>(c));else limited=true;c=get();}
    auto pushed=put(c);if(!pushed)return pushed.error();if(c==EOF&&std::ferror(in_))return make_error(input_error::read_failure);if(limited)return make_error(input_error::resource_limit);return T(std::move(value));
  }
  template<class T> Result<T> floating(std::string_view p={}){
#if defined(__APPLE__) && defined(_LIBCPP_VERSION)
    (void)p;
    static_assert(!std::is_same_v<T,T>, "floating-point vix::input is unavailable with this macOS libc++: floating std::from_chars is absent");
    return make_error(input_error::invalid_syntax);
#else
    std::lock_guard lock(input_mutex());auto pr=prompt(p);if(!pr)return pr.error();auto start=first();if(!start)return start.error();int c=start.value();char value[max_float_token_bytes];std::size_t used=0;bool limited=false;
    while(c!=EOF&&!space(c)){if(used<max_float_token_bytes)value[used++]=static_cast<char>(c);else limited=true;c=get();}
    auto pushed=put(c);if(!pushed)return pushed.error();if(c==EOF&&std::ferror(in_))return make_error(input_error::read_failure);if(limited)return make_error(input_error::resource_limit);T result{};auto [end,ec]=std::from_chars(value,value+used,result);if(ec==std::errc::result_out_of_range)return make_error(input_error::numeric_range);if(ec!=std::errc{}||end!=value+used)return make_error(input_error::invalid_syntax);return result;
#endif
  }
};
}
namespace vix {
inline Result<std::string> input(std::string_view prompt={}){
  input_detail::Reader reader;return reader.line(prompt);
}
template<class T> Result<T> input(std::string_view prompt={}){
  input_detail::Reader reader;
  if constexpr(std::is_same_v<T,std::string>)return reader.token<T>(prompt);
  else if constexpr(std::is_integral_v<T>&&!std::is_same_v<T,bool>)return reader.integer<T>(prompt);
  else if constexpr(std::is_floating_point_v<T>)return reader.floating<T>(prompt);
  else static_assert(sizeof(T)==0,"vix::input candidate supports string, non-bool integers, and floating-point types");
}
}
#endif
