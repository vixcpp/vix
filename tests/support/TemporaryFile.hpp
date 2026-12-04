#pragma once

#include <cstdio>
#include <filesystem>
#include <string>
#include <utility>

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <cstdlib>
#include <unistd.h>
#endif

class TemporaryFile
{
public:
  explicit TemporaryFile(const char *prefix = "vix")
  {
#if defined(_WIN32)
    (void)prefix;
    char directory[MAX_PATH]{};
    char file[MAX_PATH]{};
    if (::GetTempPathA(MAX_PATH, directory) == 0 ||
        ::GetTempFileNameA(directory, "vix", 0, file) == 0)
      return;
    path_ = file;
    FILE *opened = nullptr;
    if (::fopen_s(&opened, path_.c_str(), "wb") == 0)
      file_ = opened;
#else
    auto pattern = (std::filesystem::temp_directory_path() /
                    (std::string{prefix} + "-XXXXXX")).string();
    pattern.push_back('\0');
    const int descriptor = ::mkstemp(pattern.data());
    if (descriptor < 0)
      return;
    path_ = pattern.data();
    file_ = ::fdopen(descriptor, "wb");
    if (!file_)
    {
      (void)::close(descriptor);
      (void)::unlink(path_.c_str());
      path_.clear();
    }
#endif
  }

  TemporaryFile(const TemporaryFile &) = delete;
  TemporaryFile &operator=(const TemporaryFile &) = delete;

  ~TemporaryFile()
  {
    close();
    if (path_.empty())
      return;
#if defined(_WIN32)
    (void)::DeleteFileA(path_.c_str());
#else
    (void)::unlink(path_.c_str());
#endif
  }

  [[nodiscard]] explicit operator bool() const noexcept { return file_ != nullptr; }
  [[nodiscard]] const std::string &path() const noexcept { return path_; }
  [[nodiscard]] FILE *file() const noexcept { return file_; }

  bool close() noexcept
  {
    if (!file_)
      return true;
    FILE *file = std::exchange(file_, nullptr);
    return std::fclose(file) == 0;
  }

private:
  std::string path_;
  FILE *file_{};
};
