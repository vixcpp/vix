#include <vix/Input.hpp>
vix::Result<int> read_other(FILE* f){vix::input_detail::Reader r(f);return r.integer<int>();}
