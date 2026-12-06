#include <vix/Input.hpp>
#include <cstdio>
int main(){unsigned long long sum=0;for(;;){auto x=vix::input<long long>();if(!x){if(x.error().identity()==vix::input_error::end_of_input)break;return 2;}sum+=static_cast<unsigned long long>(x.value());}std::printf("%llu\n",sum);}
