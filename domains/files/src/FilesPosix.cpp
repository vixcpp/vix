#include <vix/files/Files.hpp>
#include <vix/files/detail/NativePath.hpp>
#include <vix/files/detail/ProcessBridge.hpp>
#include "FilesInternal.hpp"

#include <vix/detail/AllocationFailure.hpp>

#include <cerrno>
#include <climits>
#include <cstring>
#include <dirent.h>
#include <fcntl.h>
#include <limits>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <filesystem>
#include <string_view>
#include <utility>

namespace vix::files
{
  namespace
  {
    [[noreturn]] void files_contract_violation() noexcept { std::terminate(); }

    [[nodiscard]] Error file_error(ErrorIdentity identity, std::string_view message)
    {
      return detail::allocation_or_terminate([&]
      {
        return Error{identity, std::string(message)};
      });
    }

    [[nodiscard]] Error native_error(ErrorIdentity fallback, const char *operation, int error_number = errno)
    {
      ErrorIdentity identity = fallback;
      switch (error_number)
      {
      case ENOENT: identity = errors::not_found; break;
      case EEXIST: identity = errors::already_exists; break;
      case EACCES: case EPERM: identity = errors::permission_denied; break;
#ifdef ENOTCAPABLE
      case ENOTCAPABLE: identity = errors::permission_denied; break;
#endif
      case ELOOP: identity = errors::symlink_not_allowed; break;
      case ENOTDIR: identity = errors::not_a_directory; break;
      case EISDIR: identity = errors::not_a_file; break;
      case EMFILE: case ENFILE: identity = errors::resource_exhausted; break;
      case ENOSPC: identity = errors::no_space; break;
      case EROFS: identity = errors::read_only_filesystem; break;
      case ENAMETOOLONG: identity = errors::name_too_long; break;
#ifdef EDQUOT
      case EDQUOT: identity = errors::quota_exhausted; break;
#endif
      case EINTR: identity = errors::interrupted; break;
      case EIO: identity = errors::device_failure; break;
      default: break;
      }
      return detail::allocation_or_terminate([&]
      {
        return Error{identity, std::string(operation) + ": " + std::strerror(error_number)};
      });
    }

    [[nodiscard]] std::string safe_display(std::string_view value)
    {
      return detail::allocation_or_terminate([&]
      {
        std::string result;
        result.reserve(value.size());
        constexpr char hex[] = "0123456789ABCDEF";
        for (const char byte : value)
        {
          const auto c = static_cast<unsigned char>(byte);
          if (c >= 0x20 && c < 0x7f) result.push_back(static_cast<char>(c));
          else { result += "\\x"; result.push_back(hex[c >> 4]); result.push_back(hex[c & 0xf]); }
        }
        return result;
      });
    }

    [[nodiscard]] std::string join_native(std::string_view left, std::string_view right)
    {
      return detail::allocation_or_terminate([&]
      {
        if (left.empty()) return std::string(right);
        std::string out(left);
        if (out.back() != '/') out.push_back('/');
        out.append(right);
        return out;
      });
    }

    [[nodiscard]] DirectoryEntryTypeHint entry_hint(unsigned char type) noexcept
    {
      switch (type)
      {
      case DT_REG: return DirectoryEntryTypeHint::regular;
      case DT_DIR: return DirectoryEntryTypeHint::directory;
      case DT_LNK: return DirectoryEntryTypeHint::symlink;
      case DT_UNKNOWN: return DirectoryEntryTypeHint::unknown;
      default: return DirectoryEntryTypeHint::other;
      }
    }

    [[nodiscard]] FileType file_type(mode_t mode) noexcept
    {
      if (S_ISREG(mode)) return FileType::regular;
      if (S_ISDIR(mode)) return FileType::directory;
      return FileType::other;
    }

    [[nodiscard]] std::optional<WallInstant> modified_time(const struct stat &value) noexcept
    {
#if defined(__APPLE__)
      const auto seconds = value.st_mtimespec.tv_sec;
      const auto nanos = value.st_mtimespec.tv_nsec;
#else
      const auto seconds = value.st_mtim.tv_sec;
      const auto nanos = value.st_mtim.tv_nsec;
#endif
      if (seconds > std::numeric_limits<std::int64_t>::max() / 1'000'000'000LL ||
          seconds < std::numeric_limits<std::int64_t>::min() / 1'000'000'000LL) return std::nullopt;
      return WallInstant::from_unix_nanoseconds(static_cast<std::int64_t>(seconds) * 1'000'000'000LL + nanos);
    }

    [[nodiscard]] bool has_read(FileAccess access) noexcept { return access == FileAccess::read || access == FileAccess::read_write; }
    [[nodiscard]] bool has_write(FileAccess access) noexcept { return access == FileAccess::write || access == FileAccess::read_write; }

    [[nodiscard]] Result<void> close_descriptor(int &descriptor, std::optional<Error> &saved)
    {
      if (descriptor < 0)
      {
        if (saved) return *saved;
        return Result<void>::success();
      }
      const int closing = descriptor;
      descriptor = -1;
      if (::close(closing) == 0) return Result<void>::success();
      saved.emplace(native_error(errors::close_failed, "close"));
      return *saved;
    }
  } // namespace

  Path::Path(std::string native) noexcept : native_(std::move(native)) {}
  Path::Path(const Path &other) : native_(detail::allocation_or_terminate([&] { return std::string(other.native_); })) {}
  Path::Path(Path &&) noexcept = default;
  Path &Path::operator=(const Path &other)
  {
    if (this != &other) native_ = detail::allocation_or_terminate([&] { return std::string(other.native_); });
    return *this;
  }
  Path &Path::operator=(Path &&) noexcept = default;
  bool operator==(const Path &left, const Path &right) noexcept { return left.native_ == right.native_; }
  bool operator!=(const Path &left, const Path &right) noexcept { return !(left == right); }
  Result<Path> Path::from_utf8(std::string_view value)
  {
    if (value.find('\0') != std::string_view::npos) return file_error(errors::invalid_path, "path contains NUL");
    if (!detail_valid_utf8(value)) return file_error(errors::path_not_utf8, "path is not valid UTF-8");
    return detail::allocation_or_terminate([&] { return Path{std::string(value)}; });
  }
  Result<std::string> Path::to_utf8() const
  {
    if (!detail_valid_utf8(native_)) return file_error(errors::path_not_utf8, "path is not losslessly UTF-8");
    return detail::allocation_or_terminate([&] { return std::string(native_); });
  }
  std::string Path::display() const { return safe_display(native_); }
  bool Path::empty() const noexcept { return native_.empty(); }
  bool Path::is_absolute() const noexcept { return !native_.empty() && native_.front() == '/'; }
  bool Path::is_relative() const noexcept { return !is_absolute(); }
  Path Path::lexically_normal() const
  {
    return detail::allocation_or_terminate([&]
    {
      std::vector<std::string_view> parts;
      std::size_t start = 0;
      while (start <= native_.size())
      {
        const auto end = native_.find('/', start);
        const auto part = std::string_view{native_}.substr(
            start,
            end == std::string::npos ? native_.size() - start : end - start);
        if (!part.empty() && part != ".")
        {
          if (part == ".." && !parts.empty() && parts.back() != "..") parts.pop_back();
          else if (part != ".." || !is_absolute()) parts.push_back(part);
        }
        if (end == std::string::npos) break;
        start = end + 1;
      }
      std::string result = is_absolute() ? "/" : "";
      for (const auto part : parts)
      {
        if (!result.empty() && result.back() != '/') result.push_back('/');
        result.append(part);
      }
      if (result.empty()) result = is_absolute() ? "/" : ".";
      return Path{std::move(result)};
    });
  }
  Path Path::joined(const Path &relative) const
  {
    if (!relative.is_relative()) files_contract_violation();
    return Path{join_native(native_, relative.native_)};
  }
  std::optional<Path> Path::parent() const
  {
    if (native_.empty()) return std::nullopt;
    const auto end = native_.find_last_not_of('/');
    if (end == std::string::npos) return std::nullopt;
    const auto slash = native_.find_last_of('/', end);
    if (slash == std::string::npos) return std::nullopt;
    return detail::allocation_or_terminate([&] { return std::optional<Path>{Path{native_.substr(0, slash == 0 ? 1 : slash)}}; });
  }
  std::optional<Path> Path::filename() const
  {
    const auto end = native_.find_last_not_of('/');
    if (end == std::string::npos) return std::nullopt;
    const auto slash = native_.find_last_of('/', end);
    return detail::allocation_or_terminate([&] { return std::optional<Path>{Path{native_.substr(slash == std::string::npos ? 0 : slash + 1, end - (slash == std::string::npos ? 0 : slash + 1) + 1)}}; });
  }
  std::optional<Path> Path::extension() const
  {
    const auto base = filename();
    if (!base) return std::nullopt;
    const auto dot = base->native_.find_last_of('.');
    if (dot == std::string::npos || dot == 0) return std::nullopt;
    return detail::allocation_or_terminate([&] { return std::optional<Path>{Path{base->native_.substr(dot)}}; });
  }
  Path detail_path_from_native(std::string value) { return Path{std::move(value)}; }
  const std::string &detail_native_path(const Path &path) noexcept { return path.native_; }

  DirectoryEntry::DirectoryEntry(Path path, DirectoryEntryTypeHint hint) noexcept : path_(std::move(path)), type_hint_(hint) {}

  File::File(int descriptor, FileAccess access, OpenDisposition disposition, bool append) noexcept
      : descriptor_(descriptor), access_(access), disposition_(disposition), append_(append) {}
  File::File(File &&other) noexcept
      : descriptor_(std::exchange(other.descriptor_, -1)),
        access_(other.access_),
        disposition_(other.disposition_),
        append_(other.append_),
        close_error_(std::move(other.close_error_))
  {
  }
  File::~File() { if (descriptor_ >= 0) (void)::close(descriptor_); }
  bool File::is_open() const noexcept { return descriptor_ >= 0; }
  FileAccess File::access() const noexcept { if (!is_open()) files_contract_violation(); return access_; }
  OpenDisposition File::disposition() const noexcept { if (!is_open()) files_contract_violation(); return disposition_; }
  Result<std::size_t> File::read_some(std::span<std::byte> buffer)
  {
    if (!is_open() || !has_read(access_)) files_contract_violation();
    if (buffer.empty()) return std::size_t{0};
    const auto amount = ::read(descriptor_, buffer.data(), buffer.size());
    if (amount < 0) return native_error(errors::read_failed, "read");
    return static_cast<std::size_t>(amount);
  }
  Result<std::size_t> File::write_some(std::span<const std::byte> buffer)
  {
    if (!is_open() || !has_write(access_)) files_contract_violation();
    if (buffer.empty()) return std::size_t{0};
    const auto amount = ::write(descriptor_, buffer.data(), buffer.size());
    if (amount <= 0) return native_error(errors::write_failed, "write", amount == 0 ? EIO : errno);
    return static_cast<std::size_t>(amount);
  }
  Result<std::uint64_t> File::seek(std::int64_t offset, SeekOrigin origin)
  {
    if (!is_open()) files_contract_violation();
    int native_origin = origin == SeekOrigin::begin ? SEEK_SET : origin == SeekOrigin::current ? SEEK_CUR : SEEK_END;
    const auto position = ::lseek(descriptor_, static_cast<off_t>(offset), native_origin);
    if (position < 0) return errno == EINVAL ? file_error(errors::invalid_offset, "invalid seek offset") : native_error(errors::io_failure, "seek");
    return static_cast<std::uint64_t>(position);
  }
  Result<std::uint64_t> File::tell() const
  {
    if (!is_open()) files_contract_violation();
    const auto position = ::lseek(descriptor_, 0, SEEK_CUR);
    if (position < 0) return native_error(errors::io_failure, "tell");
    return static_cast<std::uint64_t>(position);
  }
  Result<void> File::flush()
  {
    if (!is_open()) files_contract_violation();
    if (!has_write(access_)) return Result<void>::success();
    if (::fsync(descriptor_) != 0) return native_error(errors::flush_failed, "fsync");
    return Result<void>::success();
  }
  Result<void> File::close() { return close_descriptor(descriptor_, close_error_); }

  Result<File> open(const Path &path, OpenOptions options)
  {
    int flags = 0;
    flags |= options.access() == FileAccess::read ? O_RDONLY : options.access() == FileAccess::write ? O_WRONLY : O_RDWR;
#ifdef O_CLOEXEC
    flags |= O_CLOEXEC;
#endif
#ifdef O_NONBLOCK
    // Reject FIFOs and devices without blocking while opening them. fstat
    // below admits only regular files.
    flags |= O_NONBLOCK;
#endif
    bool writable = has_write(options.access());
    if (writable) flags |= O_NOFOLLOW;
    bool append = false;
    switch (options.disposition())
    {
    case OpenDisposition::existing: break;
    case OpenDisposition::open_or_create: flags |= O_CREAT; break;
    case OpenDisposition::create_new: flags |= O_CREAT | O_EXCL; break;
    case OpenDisposition::truncate_existing: flags |= O_TRUNC; break;
    case OpenDisposition::create_or_truncate: flags |= O_CREAT | O_TRUNC; break;
    case OpenDisposition::append_existing: flags |= O_APPEND; append = true; break;
    case OpenDisposition::append_or_create: flags |= O_APPEND | O_CREAT; append = true; break;
    }
    const int descriptor = ::open(detail_native_path(path).c_str(), flags, 0666);
    if (descriptor < 0) return native_error(errors::io_failure, "open");
    struct stat status{};
    if (::fstat(descriptor, &status) != 0) { const auto error = native_error(errors::io_failure, "fstat"); ::close(descriptor); return error; }
    if (!S_ISREG(status.st_mode)) { ::close(descriptor); return file_error(errors::not_a_file, "open requires a regular file"); }
    return File{descriptor, options.access(), options.disposition(), append};
  }

  Result<FileInfo> info(const Path &path)
  {
    struct stat status{};
    if (::stat(detail_native_path(path).c_str(), &status) != 0) return native_error(errors::io_failure, "stat");
    std::optional<std::uint64_t> size;
    if (S_ISREG(status.st_mode) && status.st_size >= 0) size = static_cast<std::uint64_t>(status.st_size);
    return FileInfo{file_type(status.st_mode), size, modified_time(status)};
  }

  Result<bool> exists(const Path &path)
  {
    struct stat status{};
    if (::stat(detail_native_path(path).c_str(), &status) == 0) return true;
    if (errno == ENOENT || errno == ENOTDIR) return false;
    return native_error(errors::io_failure, "stat");
  }

  Result<void> create_directory(const Path &path)
  {
    if (::mkdir(detail_native_path(path).c_str(), 0777) == 0) return Result<void>::success();
    return native_error(errors::create_failed, "mkdir");
  }

  Result<void> create_directories(const Path &path)
  {
    if (path.empty()) return file_error(errors::invalid_path, "empty path");
    std::string current = path.is_absolute() ? "/" : "";
    std::size_t start = 0;
    const auto &native = detail_native_path(path);
    while (start <= native.size())
    {
      const auto end = native.find('/', start);
      const auto part = native.substr(start, end == std::string::npos ? native.size() - start : end - start);
      if (!part.empty())
      {
        current = join_native(current, part);
        if (::mkdir(current.c_str(), 0777) != 0 && errno != EEXIST) return native_error(errors::create_failed, "mkdir");
        struct stat status{};
        if (::stat(current.c_str(), &status) != 0) return native_error(errors::create_failed, "stat");
        if (!S_ISDIR(status.st_mode)) return file_error(errors::not_a_directory, "existing path component is not a directory");
      }
      if (end == std::string::npos) break;
      start = end + 1;
    }
    return Result<void>::success();
  }

  struct DirectoryIterator::State
  {
    DIR *directory = nullptr;
    Path base;
    std::optional<Error> close_error;
    State(DIR *value, Path path) noexcept : directory(value), base(std::move(path)) {}
  };
  DirectoryIterator::DirectoryIterator(std::unique_ptr<State> state) noexcept : state_(std::move(state)) {}
  DirectoryIterator::DirectoryIterator(DirectoryIterator &&) noexcept = default;
  DirectoryIterator::~DirectoryIterator() { if (state_ && state_->directory) (void)::closedir(state_->directory); }
  bool DirectoryIterator::is_open() const noexcept { return state_ && state_->directory; }
  Result<void> DirectoryIterator::close()
  {
    if (!state_) { files_contract_violation(); }
    if (!state_->directory)
    {
      if (state_->close_error) return *state_->close_error;
      return Result<void>::success();
    }
    DIR *directory = state_->directory;
    state_->directory = nullptr;
    if (::closedir(directory) == 0) return Result<void>::success();
    state_->close_error.emplace(native_error(errors::close_failed, "closedir"));
    return *state_->close_error;
  }
  Result<std::optional<DirectoryEntry>> DirectoryIterator::next()
  {
    if (!is_open()) files_contract_violation();
    errno = 0;
    while (auto *entry = ::readdir(state_->directory))
    {
      std::string_view name(entry->d_name);
      if (name == "." || name == "..") continue;
      return detail::allocation_or_terminate([&]() -> Result<std::optional<DirectoryEntry>>
      {
        return std::optional<DirectoryEntry>{DirectoryEntry{Path{join_native(detail_native_path(state_->base), name)}, entry_hint(entry->d_type)}};
      });
    }
    if (errno != 0) return native_error(errors::io_failure, "readdir");
    return std::optional<DirectoryEntry>{};
  }
  Result<DirectoryIterator> iterate(const Path &path)
  {
    struct stat status{};
    if (::lstat(detail_native_path(path).c_str(), &status) != 0) return native_error(errors::io_failure, "lstat");
    if (S_ISLNK(status.st_mode)) return file_error(errors::symlink_not_allowed, "iteration rejects final symlink");
    if (!S_ISDIR(status.st_mode)) return file_error(errors::not_a_directory, "iteration requires a directory");
    DIR *directory = ::opendir(detail_native_path(path).c_str());
    if (!directory) return native_error(errors::io_failure, "opendir");
    return detail::allocation_or_terminate([&]() -> Result<DirectoryIterator>
    {
      return DirectoryIterator{std::make_unique<DirectoryIterator::State>(directory, path)};
    });
  }

  Result<void> remove_file(const Path &path)
  {
    struct stat status{};
    if (::lstat(detail_native_path(path).c_str(), &status) != 0) return native_error(errors::remove_failed, "lstat");
    if (S_ISDIR(status.st_mode)) return file_error(errors::not_a_file, "remove_file rejects directories");
    if (::unlink(detail_native_path(path).c_str()) == 0) return Result<void>::success();
    return native_error(errors::remove_failed, "unlink");
  }
  Result<void> remove_directory(const Path &path)
  {
    if (::rmdir(detail_native_path(path).c_str()) == 0) return Result<void>::success();
    return native_error(errors::remove_failed, "rmdir");
  }

  namespace
  {
    std::atomic<std::uint64_t> copy_temporary_sequence{0};

    Result<void> remove_tree_impl(int parent, const std::string &name,
                                  dev_t root_device, unsigned depth)
    {
      struct stat status{};
      if (::fstatat(parent, name.c_str(), &status, AT_SYMLINK_NOFOLLOW) != 0)
        return native_error(errors::remove_failed, "fstatat");
      if (!S_ISDIR(status.st_mode) || S_ISLNK(status.st_mode))
      {
        if (::unlinkat(parent, name.c_str(), 0) == 0) return Result<void>::success();
        return native_error(errors::remove_failed, "unlinkat");
      }
      if (status.st_dev != root_device)
        return file_error(errors::remove_failed, "remove_tree refuses to cross a filesystem boundary");
      if (depth >= 256)
        return file_error(errors::remove_failed, "remove_tree depth limit reached");
      const int descriptor = ::openat(parent, name.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW
#ifdef O_CLOEXEC
          | O_CLOEXEC
#endif
          );
      if (descriptor < 0) return native_error(errors::remove_failed, "openat directory");
      struct stat opened{};
      if (::fstat(descriptor, &opened) != 0 || opened.st_dev != status.st_dev ||
          opened.st_ino != status.st_ino)
      {
        (void)::close(descriptor);
        return file_error(errors::remove_failed, "remove_tree directory changed during traversal");
      }
      DIR *directory = ::fdopendir(descriptor);
      if (!directory)
      {
        const int error_number = errno;
        (void)::close(descriptor);
        return native_error(errors::remove_failed, "fdopendir", error_number);
      }
      for (;;)
      {
        errno = 0;
        auto *entry = ::readdir(directory);
        if (!entry)
        {
          const int read_error = errno;
          if (::closedir(directory) != 0) return native_error(errors::remove_failed, "closedir");
          if (read_error != 0) return native_error(errors::remove_failed, "readdir", read_error);
          break;
        }
        std::string_view child_name(entry->d_name);
        if (child_name == "." || child_name == "..") continue;
        auto removed = remove_tree_impl(::dirfd(directory), std::string(child_name),
                                        root_device, depth + 1);
        if (!removed)
        {
          if (::closedir(directory) != 0)
            return Error{errors::cleanup_failed, "remove_tree closedir failed",
                         std::move(removed).error()};
          return std::move(removed).error();
        }
      }
      struct stat current{};
      if (::fstatat(parent, name.c_str(), &current, AT_SYMLINK_NOFOLLOW) != 0)
        return native_error(errors::remove_failed, "recheck directory");
      if (!S_ISDIR(current.st_mode) || current.st_dev != status.st_dev ||
          current.st_ino != status.st_ino)
        return file_error(errors::remove_failed, "remove_tree directory changed before removal");
      if (::unlinkat(parent, name.c_str(), AT_REMOVEDIR) == 0)
        return Result<void>::success();
      return native_error(errors::remove_failed, "unlinkat directory");
    }
  }
  Result<void> remove_tree(const Path &path, RemoveTreeOptions options)
  {
    std::string root = detail_native_path(path);
    while (root.size() > 1 && root.back() == '/') root.pop_back();
    const auto separator = root.find_last_of('/');
    const std::string name = separator == std::string::npos
        ? root : root.substr(separator + 1);
    if (name.empty() || name == "." || name == "..")
      return file_error(errors::remove_failed, "remove_tree requires a named root");
    const std::string parent_path = separator == std::string::npos ? "."
        : separator == 0 ? "/" : root.substr(0, separator);
    const int parent = ::open(parent_path.c_str(), O_RDONLY | O_DIRECTORY
#ifdef O_CLOEXEC
        | O_CLOEXEC
#endif
        );
    if (parent < 0) return native_error(errors::remove_failed, "open tree parent");
    struct stat status{};
    if (::fstatat(parent, name.c_str(), &status, AT_SYMLINK_NOFOLLOW) != 0)
    {
      const int error_number = errno;
      (void)::close(parent);
      if (error_number == ENOENT && options.missing_path_policy() == MissingPathPolicy::ignore)
        return Result<void>::success();
      return native_error(errors::remove_failed, "inspect tree root", error_number);
    }
    auto result = remove_tree_impl(parent, name, status.st_dev, 0);
    if (::close(parent) != 0)
    {
      if (!result)
        return Error{errors::cleanup_failed, "remove_tree parent close failed",
                     std::move(result).error()};
      return native_error(errors::cleanup_failed, "close tree parent");
    }
    return result;
  }

  Result<void> copy_file(const Path &source, const Path &destination, CopyOptions options)
  {
    auto input = open(source, OpenOptions::existing(FileAccess::read));
    if (!input) return std::move(input).error();
    File reader = input.take();
    const int source_fd = detail_duplicate_native_handle(reader);
    if (source_fd < 0) return native_error(errors::copy_failed, "duplicate source");
    struct stat source_status{};
    const int source_stat = ::fstat(source_fd, &source_status);
    const int source_stat_error = errno;
    (void)::close(source_fd);
    if (source_stat != 0) return native_error(errors::copy_failed, "fstat source", source_stat_error);
    if (!S_ISREG(source_status.st_mode))
      return file_error(errors::not_a_file, "copy source must be a regular file");
    const auto &destination_name = detail_native_path(destination);
    auto inspect_destination = [&]() -> Result<bool>
    {
      struct stat status{};
      if (::lstat(destination_name.c_str(), &status) != 0)
      {
        if (errno == ENOENT) return false;
        return native_error(errors::copy_failed, "lstat destination");
      }
      if (S_ISLNK(status.st_mode))
        return file_error(errors::symlink_not_allowed, "copy destination final symlink is rejected");
      if (!S_ISREG(status.st_mode))
        return file_error(errors::not_a_file, "copy destination must be a regular file");
      if (status.st_dev == source_status.st_dev && status.st_ino == source_status.st_ino)
        return file_error(errors::copy_failed, "copy source and destination identify the same file");
      return true;
    };
    auto destination_exists = inspect_destination();
    if (!destination_exists) return std::move(destination_exists).error();
    if (options.destination_policy() == DestinationPolicy::create_new && destination_exists.value())
      return file_error(errors::already_exists, "copy destination already exists");
    if (options.destination_policy() == DestinationPolicy::replace_existing && !destination_exists.value())
      return file_error(errors::not_found, "copy destination does not exist");

    const auto parent = destination.parent();
    const std::string directory = parent ? detail_native_path(*parent) : ".";
    std::string temporary;
    int output_fd = -1;
    for (unsigned attempt = 0; attempt < 128; ++attempt)
    {
#if defined(__wasi__)
      // WASI Preview 2 has no real process identifier. O_EXCL still makes
      // collisions safe; the clock and counter reduce retry frequency.
      const auto creator = std::to_string(std::chrono::steady_clock::now()
          .time_since_epoch().count());
#else
      const auto creator = std::to_string(::getpid());
#endif
      temporary = join_native(directory, ".vix-copy-" + creator + "-" +
          std::to_string(copy_temporary_sequence.fetch_add(1)));
      output_fd = ::open(temporary.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW
#ifdef O_CLOEXEC
          | O_CLOEXEC
#endif
          , 0600);
      if (output_fd >= 0 || errno != EEXIST) break;
    }
    if (output_fd < 0) return native_error(errors::copy_failed, "create copy staging file");
    auto buffer = detail::allocation_or_terminate([] { return std::vector<std::byte>(64 * 1024); });
    Error transfer_error{errors::copy_failed};
    bool failed = false;
    while (!failed)
    {
      auto read = reader.read_some(buffer);
      if (!read) { transfer_error = std::move(read).error(); failed = true; break; }
      if (read.value() == 0) break;
      std::size_t position = 0;
      while (position < read.value())
      {
        const auto amount = ::write(output_fd, buffer.data() + position, read.value() - position);
        if (amount <= 0)
        {
          transfer_error = native_error(errors::write_failed, "write copy staging file", amount == 0 ? EIO : errno);
          failed = true;
          break;
        }
        position += static_cast<std::size_t>(amount);
      }
    }
    auto reader_closed = reader.close();
    const int output_close = ::close(output_fd);
    const int output_close_error = errno;
    if (!failed && !reader_closed) { transfer_error = std::move(reader_closed).error(); failed = true; }
    if (!failed && output_close != 0)
    {
      transfer_error = native_error(errors::close_failed, "close copy staging file", output_close_error);
      failed = true;
    }
    if (!failed)
    {
      // Recheck identity before publication; a concurrent alias must not
      // replace the source inode. Only the staging path is owned by this copy.
      auto current = inspect_destination();
      if (!current) { transfer_error = std::move(current).error(); failed = true; }
      else if (options.destination_policy() == DestinationPolicy::replace_existing && !current.value())
      { transfer_error = file_error(errors::not_found, "copy destination disappeared"); failed = true; }
      else if (options.destination_policy() == DestinationPolicy::create_new)
      {
        if (::link(temporary.c_str(), destination_name.c_str()) != 0)
        { transfer_error = native_error(errors::copy_failed, "publish new copy"); failed = true; }
      }
      else if (::rename(temporary.c_str(), destination_name.c_str()) != 0)
      { transfer_error = native_error(errors::copy_failed, "publish copy"); failed = true; }
      else temporary.clear();
    }
    if (!temporary.empty() && ::unlink(temporary.c_str()) != 0)
      return detail::allocation_or_terminate([&]
      {
        return Error{errors::cleanup_failed, std::string("copy staging cleanup failed"), std::move(transfer_error)};
      });
    if (!failed) return Result<void>::success();
    return transfer_error;
  }

  Result<void> rename_replace(const Path &source, const Path &destination, RenameOptions)
  {
    if (::rename(detail_native_path(source).c_str(), detail_native_path(destination).c_str()) == 0) return Result<void>::success();
    if (errno == EXDEV) return file_error(errors::not_same_filesystem, "rename requires one filesystem");
    return native_error(errors::rename_failed, "rename");
  }

  int detail_duplicate_native_handle(const File &file) noexcept
  {
    if (!file.is_open())
    {
      files_contract_violation();
    }
    return ::fcntl(file.descriptor_, F_DUPFD_CLOEXEC, 0);
  }

  std::intptr_t detail_duplicate_process_handle(const File &file) noexcept
  {
    return static_cast<std::intptr_t>(detail_duplicate_native_handle(file));
  }

  bool detail_set_process_handle_inheritable(std::intptr_t handle, bool inheritable) noexcept
  {
    if (handle < 0) return false;
    const int descriptor = static_cast<int>(handle);
    const int flags = ::fcntl(descriptor, F_GETFD);
    if (flags < 0) return false;
    const int updated = inheritable ? (flags & ~FD_CLOEXEC) : (flags | FD_CLOEXEC);
    return ::fcntl(descriptor, F_SETFD, updated) == 0;
  }

  bool detail_close_process_handle(std::intptr_t handle) noexcept
  {
    if (handle < 0) return false;
    return ::close(static_cast<int>(handle)) == 0;
  }
} // namespace vix::files
