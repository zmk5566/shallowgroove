#pragma once
#include <faust/dsp/dsp.h>
#include <memory>
#include <string>

namespace sg {

struct WasmFactoryImpl;

class WasmFactory {
public:
    WasmFactory() = default;
    ~WasmFactory();
    WasmFactory(WasmFactory&&) noexcept;
    WasmFactory& operator=(WasmFactory&&) noexcept;
    WasmFactory(const WasmFactory&) = delete;
    WasmFactory& operator=(const WasmFactory&) = delete;

    explicit operator bool() const noexcept { return impl != nullptr; }
    std::unique_ptr<::dsp> createInstance() const;

    static WasmFactory compile(const std::string& name,
                               const std::string& checkedSource,
                               const std::string& faustLibraryDir,
                               const std::string& cacheDir,
                               const std::string& cacheKey);

private:
    explicit WasmFactory(std::shared_ptr<WasmFactoryImpl> p) : impl(std::move(p)) {}
    std::shared_ptr<WasmFactoryImpl> impl;
};

} // namespace sg
