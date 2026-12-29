#if defined(_WIN32) && !defined(NOMINMAX)
#define NOMINMAX
#endif
#include "WasmDsp.h"
#include <faust/dsp/libfaust.h>
#include <faust/gui/JSONUIDecoder.h>
#include <wasmtime.h>
#ifdef min
#undef min
#endif
#ifdef max
#undef max
#endif

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <stdexcept>
#include <vector>

namespace sg {
namespace {

constexpr int kMaxWasmBlock = 512;

std::string wasmtimeErrorString(wasmtime_error_t* err) {
    if (!err) return {};
    wasm_byte_vec_t msg;
    wasmtime_error_message(err, &msg);
    std::string out(msg.data, msg.size);
    wasm_byte_vec_delete(&msg);
    wasmtime_error_delete(err);
    return out;
}

std::string trapString(wasm_trap_t* trap) {
    if (!trap) return {};
    wasm_byte_vec_t msg;
    wasm_trap_message(trap, &msg);
    std::string out(msg.data, msg.size);
    wasm_byte_vec_delete(&msg);
    wasm_trap_delete(trap);
    return out;
}

// Shared Cranelift JIT Wasmtime engine (thread-safe for module creation & instantiation).
wasm_engine_t* sharedWasmEngine() {
    static struct EngineHolder {
        wasm_engine_t* engine = nullptr;
        EngineHolder() {
            wasm_config_t* cfg = wasm_config_new();
            wasmtime_config_strategy_set(cfg, WASMTIME_STRATEGY_CRANELIFT);
            wasmtime_config_cranelift_opt_level_set(cfg, WASMTIME_OPT_LEVEL_SPEED);
            wasmtime_config_parallel_compilation_set(cfg, true);
            engine = wasm_engine_new_with_config(cfg);
        }
        ~EngineHolder() {
            if (engine) wasm_engine_delete(engine);
        }
    } holder;
    if (!holder.engine) throw std::runtime_error("Failed to initialize Wasmtime JIT engine");
    return holder.engine;
}

// Fast unchecked math host callbacks for Faust WASM modules.
// Explicit non-overloaded wrappers avoid taking addresses of std:: math functions
// (unspecified in C++20 and error-prone with MSVC <cmath> overloads).
#define SG_WASM_MATH1F(name, expr) \
    wasm_trap_t* math1f_##name(void*, wasmtime_caller_t*, wasmtime_val_raw_t* args, size_t) { \
        const float x = args[0].f32; \
        args[0].f32 = static_cast<float>(expr); \
        return nullptr; \
    }
#define SG_WASM_MATH2F(name, expr) \
    wasm_trap_t* math2f_##name(void*, wasmtime_caller_t*, wasmtime_val_raw_t* args, size_t) { \
        const float a = args[0].f32; \
        const float b = args[1].f32; \
        args[0].f32 = static_cast<float>(expr); \
        return nullptr; \
    }
#define SG_WASM_MATH1D(name, expr) \
    wasm_trap_t* math1d_##name(void*, wasmtime_caller_t*, wasmtime_val_raw_t* args, size_t) { \
        const double x = args[0].f64; \
        args[0].f64 = static_cast<double>(expr); \
        return nullptr; \
    }
#define SG_WASM_MATH2D(name, expr) \
    wasm_trap_t* math2d_##name(void*, wasmtime_caller_t*, wasmtime_val_raw_t* args, size_t) { \
        const double a = args[0].f64; \
        const double b = args[1].f64; \
        args[0].f64 = static_cast<double>(expr); \
        return nullptr; \
    }

SG_WASM_MATH1F(acosf, std::acos(x))
SG_WASM_MATH1F(asinf, std::asin(x))
SG_WASM_MATH1F(atanf, std::atan(x))
SG_WASM_MATH1F(acoshf, std::acosh(x))
SG_WASM_MATH1F(asinhf, std::asinh(x))
SG_WASM_MATH1F(atanhf, std::atanh(x))
SG_WASM_MATH1F(cbrtf, std::cbrt(x))
SG_WASM_MATH1F(ceilf, std::ceil(x))
SG_WASM_MATH1F(cosf, std::cos(x))
SG_WASM_MATH1F(coshf, std::cosh(x))
SG_WASM_MATH1F(expf, std::exp(x))
SG_WASM_MATH1F(exp2f, std::exp2(x))
SG_WASM_MATH1F(exp10f, std::pow(10.0f, x))
SG_WASM_MATH1F(fabsf, std::fabs(x))
SG_WASM_MATH1F(floorf, std::floor(x))
SG_WASM_MATH1F(logf, std::log(x))
SG_WASM_MATH1F(log10f, std::log10(x))
SG_WASM_MATH1F(log2f, std::log2(x))
SG_WASM_MATH1F(rintf, std::rint(x))
SG_WASM_MATH1F(roundf, std::round(x))
SG_WASM_MATH1F(sinf, std::sin(x))
SG_WASM_MATH1F(sinhf, std::sinh(x))
SG_WASM_MATH1F(sqrtf, std::sqrt(x))
SG_WASM_MATH1F(tanf, std::tan(x))
SG_WASM_MATH1F(tanhf, std::tanh(x))
SG_WASM_MATH1F(truncf, std::trunc(x))

SG_WASM_MATH2F(atan2f, std::atan2(a, b))
SG_WASM_MATH2F(copysignf, std::copysign(a, b))
SG_WASM_MATH2F(fmaxf, a > b ? a : b)
SG_WASM_MATH2F(fminf, a < b ? a : b)
SG_WASM_MATH2F(fmodf, std::fmod(a, b))
SG_WASM_MATH2F(hypotf, std::hypot(a, b))
SG_WASM_MATH2F(powf, std::pow(a, b))
SG_WASM_MATH2F(remainderf, std::remainder(a, b))

SG_WASM_MATH1D(acos, std::acos(x))
SG_WASM_MATH1D(asin, std::asin(x))
SG_WASM_MATH1D(atan, std::atan(x))
SG_WASM_MATH1D(acosh, std::acosh(x))
SG_WASM_MATH1D(asinh, std::asinh(x))
SG_WASM_MATH1D(atanh, std::atanh(x))
SG_WASM_MATH1D(cbrt, std::cbrt(x))
SG_WASM_MATH1D(ceil, std::ceil(x))
SG_WASM_MATH1D(cos, std::cos(x))
SG_WASM_MATH1D(cosh, std::cosh(x))
SG_WASM_MATH1D(exp, std::exp(x))
SG_WASM_MATH1D(exp2, std::exp2(x))
SG_WASM_MATH1D(exp10, std::pow(10.0, x))
SG_WASM_MATH1D(fabs, std::fabs(x))
SG_WASM_MATH1D(floor, std::floor(x))
SG_WASM_MATH1D(log, std::log(x))
SG_WASM_MATH1D(log10, std::log10(x))
SG_WASM_MATH1D(log2, std::log2(x))
SG_WASM_MATH1D(rint, std::rint(x))
SG_WASM_MATH1D(round, std::round(x))
SG_WASM_MATH1D(sin, std::sin(x))
SG_WASM_MATH1D(sinh, std::sinh(x))
SG_WASM_MATH1D(sqrt, std::sqrt(x))
SG_WASM_MATH1D(tan, std::tan(x))
SG_WASM_MATH1D(tanh, std::tanh(x))
SG_WASM_MATH1D(trunc, std::trunc(x))

SG_WASM_MATH2D(atan2, std::atan2(a, b))
SG_WASM_MATH2D(copysign, std::copysign(a, b))
SG_WASM_MATH2D(fmax, a > b ? a : b)
SG_WASM_MATH2D(fmin, a < b ? a : b)
SG_WASM_MATH2D(fmod, std::fmod(a, b))
SG_WASM_MATH2D(hypot, std::hypot(a, b))
SG_WASM_MATH2D(pow, std::pow(a, b))
SG_WASM_MATH2D(remainder, std::remainder(a, b))

#undef SG_WASM_MATH1F
#undef SG_WASM_MATH2F
#undef SG_WASM_MATH1D
#undef SG_WASM_MATH2D

wasm_trap_t* math1i_abs(void*, wasmtime_caller_t*, wasmtime_val_raw_t* args, size_t) {
    args[0].i32 = args[0].i32 < 0 ? -args[0].i32 : args[0].i32;
    return nullptr;
}

void defineEnvFunc(wasmtime_linker_t* linker, const char* bareName,
                   const wasm_functype_t* ty, wasmtime_func_unchecked_callback_t cb) {
    // Register both "_name" (Faust default) and "name".
    std::string prefixed = std::string("_") + bareName;
    if (auto* err = wasmtime_linker_define_func_unchecked(
            linker, "env", 3, prefixed.data(), prefixed.size(), ty, cb, nullptr, nullptr))
        wasmtime_error_delete(err);
    if (auto* err = wasmtime_linker_define_func_unchecked(
            linker, "env", 3, bareName, std::strlen(bareName), ty, cb, nullptr, nullptr))
        wasmtime_error_delete(err);
}

void registerMathImports(wasmtime_linker_t* linker) {
    wasm_functype_t* f32_1 = wasm_functype_new_1_1(wasm_valtype_new_f32(), wasm_valtype_new_f32());
    wasm_functype_t* f32_2 = wasm_functype_new_2_1(wasm_valtype_new_f32(), wasm_valtype_new_f32(), wasm_valtype_new_f32());
    wasm_functype_t* f64_1 = wasm_functype_new_1_1(wasm_valtype_new_f64(), wasm_valtype_new_f64());
    wasm_functype_t* f64_2 = wasm_functype_new_2_1(wasm_valtype_new_f64(), wasm_valtype_new_f64(), wasm_valtype_new_f64());
    wasm_functype_t* i32_1 = wasm_functype_new_1_1(wasm_valtype_new_i32(), wasm_valtype_new_i32());

    defineEnvFunc(linker, "acosf", f32_1, math1f_acosf);
    defineEnvFunc(linker, "asinf", f32_1, math1f_asinf);
    defineEnvFunc(linker, "atanf", f32_1, math1f_atanf);
    defineEnvFunc(linker, "acoshf", f32_1, math1f_acoshf);
    defineEnvFunc(linker, "asinhf", f32_1, math1f_asinhf);
    defineEnvFunc(linker, "atanhf", f32_1, math1f_atanhf);
    defineEnvFunc(linker, "cbrtf", f32_1, math1f_cbrtf);
    defineEnvFunc(linker, "ceilf", f32_1, math1f_ceilf);
    defineEnvFunc(linker, "cosf", f32_1, math1f_cosf);
    defineEnvFunc(linker, "coshf", f32_1, math1f_coshf);
    defineEnvFunc(linker, "expf", f32_1, math1f_expf);
    defineEnvFunc(linker, "exp2f", f32_1, math1f_exp2f);
    defineEnvFunc(linker, "exp10f", f32_1, math1f_exp10f);
    defineEnvFunc(linker, "fabsf", f32_1, math1f_fabsf);
    defineEnvFunc(linker, "floorf", f32_1, math1f_floorf);
    defineEnvFunc(linker, "logf", f32_1, math1f_logf);
    defineEnvFunc(linker, "log10f", f32_1, math1f_log10f);
    defineEnvFunc(linker, "log2f", f32_1, math1f_log2f);
    defineEnvFunc(linker, "rintf", f32_1, math1f_rintf);
    defineEnvFunc(linker, "roundf", f32_1, math1f_roundf);
    defineEnvFunc(linker, "sinf", f32_1, math1f_sinf);
    defineEnvFunc(linker, "sinhf", f32_1, math1f_sinhf);
    defineEnvFunc(linker, "sqrtf", f32_1, math1f_sqrtf);
    defineEnvFunc(linker, "tanf", f32_1, math1f_tanf);
    defineEnvFunc(linker, "tanhf", f32_1, math1f_tanhf);
    defineEnvFunc(linker, "truncf", f32_1, math1f_truncf);

    defineEnvFunc(linker, "atan2f", f32_2, math2f_atan2f);
    defineEnvFunc(linker, "copysignf", f32_2, math2f_copysignf);
    defineEnvFunc(linker, "fmaxf", f32_2, math2f_fmaxf);
    defineEnvFunc(linker, "fminf", f32_2, math2f_fminf);
    defineEnvFunc(linker, "fmodf", f32_2, math2f_fmodf);
    defineEnvFunc(linker, "hypotf", f32_2, math2f_hypotf);
    defineEnvFunc(linker, "maxf", f32_2, math2f_fmaxf);
    defineEnvFunc(linker, "minf", f32_2, math2f_fminf);
    defineEnvFunc(linker, "powf", f32_2, math2f_powf);
    defineEnvFunc(linker, "remainderf", f32_2, math2f_remainderf);

    defineEnvFunc(linker, "acos", f64_1, math1d_acos);
    defineEnvFunc(linker, "asin", f64_1, math1d_asin);
    defineEnvFunc(linker, "atan", f64_1, math1d_atan);
    defineEnvFunc(linker, "acosh", f64_1, math1d_acosh);
    defineEnvFunc(linker, "asinh", f64_1, math1d_asinh);
    defineEnvFunc(linker, "atanh", f64_1, math1d_atanh);
    defineEnvFunc(linker, "cbrt", f64_1, math1d_cbrt);
    defineEnvFunc(linker, "ceil", f64_1, math1d_ceil);
    defineEnvFunc(linker, "cos", f64_1, math1d_cos);
    defineEnvFunc(linker, "cosh", f64_1, math1d_cosh);
    defineEnvFunc(linker, "exp", f64_1, math1d_exp);
    defineEnvFunc(linker, "exp2", f64_1, math1d_exp2);
    defineEnvFunc(linker, "exp10", f64_1, math1d_exp10);
    defineEnvFunc(linker, "fabs", f64_1, math1d_fabs);
    defineEnvFunc(linker, "floor", f64_1, math1d_floor);
    defineEnvFunc(linker, "log", f64_1, math1d_log);
    defineEnvFunc(linker, "log10", f64_1, math1d_log10);
    defineEnvFunc(linker, "log2", f64_1, math1d_log2);
    defineEnvFunc(linker, "rint", f64_1, math1d_rint);
    defineEnvFunc(linker, "round", f64_1, math1d_round);
    defineEnvFunc(linker, "sin", f64_1, math1d_sin);
    defineEnvFunc(linker, "sinh", f64_1, math1d_sinh);
    defineEnvFunc(linker, "sqrt", f64_1, math1d_sqrt);
    defineEnvFunc(linker, "tan", f64_1, math1d_tan);
    defineEnvFunc(linker, "tanh", f64_1, math1d_tanh);
    defineEnvFunc(linker, "trunc", f64_1, math1d_trunc);

    defineEnvFunc(linker, "atan2", f64_2, math2d_atan2);
    defineEnvFunc(linker, "copysign", f64_2, math2d_copysign);
    defineEnvFunc(linker, "fmax", f64_2, math2d_fmax);
    defineEnvFunc(linker, "fmin", f64_2, math2d_fmin);
    defineEnvFunc(linker, "fmod", f64_2, math2d_fmod);
    defineEnvFunc(linker, "hypot", f64_2, math2d_hypot);
    defineEnvFunc(linker, "max", f64_2, math2d_fmax);
    defineEnvFunc(linker, "min", f64_2, math2d_fmin);
    defineEnvFunc(linker, "pow", f64_2, math2d_pow);
    defineEnvFunc(linker, "remainder", f64_2, math2d_remainder);

    defineEnvFunc(linker, "abs", i32_1, math1i_abs);

    wasm_functype_delete(f32_1);
    wasm_functype_delete(f32_2);
    wasm_functype_delete(f64_1);
    wasm_functype_delete(f64_2);
    wasm_functype_delete(i32_1);
}

std::string readFileBytes(const std::filesystem::path& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return {};
    return {std::istreambuf_iterator<char>(in), {}};
}

void writeFileAtomic(const std::filesystem::path& path, const void* data, size_t size) {
    try {
        std::filesystem::create_directories(path.parent_path());
        auto tmp = path;
        tmp += ".tmp";
        {
            std::ofstream out(tmp, std::ios::binary | std::ios::trunc);
            if (!out) return;
            out.write(static_cast<const char*>(data), static_cast<std::streamsize>(size));
            out.flush();
            if (!out) return;
        }
        std::error_code ec;
        std::filesystem::rename(tmp, path, ec);
        if (ec) std::filesystem::remove(tmp, ec);
    } catch (...) {
        // Caching is best-effort.
    }
}

struct TempDirGuard {
    std::filesystem::path dir;
    ~TempDirGuard() {
        if (!dir.empty()) {
            std::error_code ec;
            std::filesystem::remove_all(dir, ec);
        }
    }
};

} // namespace

struct WasmFactoryImpl {
    wasmtime_module_t* module = nullptr;
    std::string json;
    std::unique_ptr<JSONUIDecoderReal<float>> decoder;
    int numInputs = 0;
    int numOutputs = 0;
    int dspSize = 0;

    ~WasmFactoryImpl() {
        if (module) wasmtime_module_delete(module);
    }
};

namespace {

class WasmDspInstance final : public ::dsp {
public:
    explicit WasmDspInstance(std::shared_ptr<WasmFactoryImpl> factory)
        : factory_(std::move(factory)),
          numInputs_(factory_->numInputs),
          numOutputs_(factory_->numOutputs),
          dspSize_(std::max(64, factory_->dspSize)) {
        wasm_engine_t* engine = sharedWasmEngine();
        store_ = wasmtime_store_new(engine, nullptr, nullptr);
        if (!store_) throw std::runtime_error("Failed to create Wasmtime store");
        ctx_ = wasmtime_store_context(store_);

        // Compute linear memory layout:
        // [0 .. dspSize_) -> Faust DSP struct
        // [inPtrTable_]   -> int32_t[numInputs_]
        // [outPtrTable_]  -> int32_t[numOutputs_]
        // [inBufBase_]    -> float[numInputs_ * kMaxWasmBlock]
        // [outBufBase_]   -> float[numOutputs_ * kMaxWasmBlock]
        const uint32_t ioBase = static_cast<uint32_t>((dspSize_ + 63) & ~63);
        inPtrTable_ = ioBase;
        outPtrTable_ = inPtrTable_ + 64u;
        inBufBase_ = outPtrTable_ + 64u;
        outBufBase_ = inBufBase_ + static_cast<uint32_t>(numInputs_ * kMaxWasmBlock * sizeof(float));
        const uint32_t totalBytes =
            outBufBase_ + static_cast<uint32_t>(numOutputs_ * kMaxWasmBlock * sizeof(float)) + 4096u;
        uint32_t pages = std::max<uint32_t>(1u, (totalBytes + 65535u) / 65536u);
        {
            wasm_importtype_vec_t imports{};
            wasmtime_module_imports(factory_->module, &imports);
            for (size_t i = 0; i < imports.size; ++i) {
                const wasm_externtype_t* et = wasm_importtype_type(imports.data[i]);
                if (wasm_externtype_kind(et) == WASM_EXTERN_MEMORY) {
                    const wasm_memorytype_t* mt = wasm_externtype_as_memorytype_const(et);
                    const uint64_t minPages = wasmtime_memorytype_minimum(mt);
                    if (minPages > pages) pages = static_cast<uint32_t>(minPages);
                }
            }
            wasm_importtype_vec_delete(&imports);
        }

        wasm_limits_t limits{pages, wasm_limits_max_default};
        wasm_memorytype_t* memType = wasm_memorytype_new(&limits);
        if (auto* err = wasmtime_memory_new(ctx_, memType, &memory_)) {
            wasm_memorytype_delete(memType);
            throw std::runtime_error("Wasmtime memory allocation failed: " + wasmtimeErrorString(err));
        }
        wasm_memorytype_delete(memType);

        wasmtime_linker_t* linker = wasmtime_linker_new(engine);
        wasmtime_linker_allow_shadowing(linker, true);
        registerMathImports(linker);

        wasmtime_extern_t memExtern{};
        memExtern.kind = WASMTIME_EXTERN_MEMORY;
        memExtern.of.memory = memory_;
        if (auto* err = wasmtime_linker_define(linker, ctx_, "env", 3, "memory", 6, &memExtern)) {
            wasmtime_linker_delete(linker);
            throw std::runtime_error("Wasmtime memory bind failed: " + wasmtimeErrorString(err));
        }

        wasm_trap_t* trap = nullptr;
        wasmtime_error_t* err = wasmtime_linker_instantiate(linker, ctx_, factory_->module, &instance_, &trap);
        wasmtime_linker_delete(linker);
        if (err) throw std::runtime_error("Wasmtime instantiate failed: " + wasmtimeErrorString(err));
        if (trap) throw std::runtime_error("Wasmtime instantiate trap: " + trapString(trap));

        memBase_ = wasmtime_memory_data(ctx_, &memory_);
        memSize_ = wasmtime_memory_data_size(ctx_, &memory_);
        if (!memBase_ || memSize_ < totalBytes)
            throw std::runtime_error("Wasmtime linear memory smaller than expected");

        // Pre-populate channel pointer tables inside WASM memory (fixed for lifetime of instance).
        auto* inTable = reinterpret_cast<int32_t*>(memBase_ + inPtrTable_);
        for (int c = 0; c < numInputs_; ++c)
            inTable[c] = static_cast<int32_t>(inBufBase_ + static_cast<uint32_t>(c * kMaxWasmBlock * sizeof(float)));
        auto* outTable = reinterpret_cast<int32_t*>(memBase_ + outPtrTable_);
        for (int c = 0; c < numOutputs_; ++c)
            outTable[c] = static_cast<int32_t>(outBufBase_ + static_cast<uint32_t>(c * kMaxWasmBlock * sizeof(float)));

        fnInit_ = requireFunc("init");
        fnInstanceInit_ = requireFunc("instanceInit");
        fnInstanceConstants_ = requireFunc("instanceConstants");
        fnInstanceResetUI_ = requireFunc("instanceResetUserInterface");
        fnInstanceClear_ = requireFunc("instanceClear");
        fnCompute_ = requireFunc("compute");
        fnGetSampleRate_ = requireFunc("getSampleRate");
    }

    ~WasmDspInstance() override {
        if (store_) wasmtime_store_delete(store_);
    }

    int getNumInputs() override { return numInputs_; }
    int getNumOutputs() override { return numOutputs_; }

    void buildUserInterface(UI* ui) override {
        factory_->decoder->buildUserInterface(ui, reinterpret_cast<char*>(memBase_));
    }

    int getSampleRate() override {
        wasmtime_val_raw_t args[1]{};
        args[0].i32 = 0;
        callUnchecked(fnGetSampleRate_, args, 1);
        return args[0].i32;
    }

    void init(int sampleRate) override {
        sampleRate_ = sampleRate;
        wasmtime_val_raw_t args[2]{};
        args[0].i32 = 0;
        args[1].i32 = sampleRate;
        callUnchecked(fnInit_, args, 2);
    }

    void instanceInit(int sampleRate) override {
        sampleRate_ = sampleRate;
        wasmtime_val_raw_t args[2]{};
        args[0].i32 = 0;
        args[1].i32 = sampleRate;
        callUnchecked(fnInstanceInit_, args, 2);
    }

    void instanceConstants(int sampleRate) override {
        sampleRate_ = sampleRate;
        wasmtime_val_raw_t args[2]{};
        args[0].i32 = 0;
        args[1].i32 = sampleRate;
        callUnchecked(fnInstanceConstants_, args, 2);
    }

    void instanceResetUserInterface() override {
        wasmtime_val_raw_t args[1]{};
        args[0].i32 = 0;
        callUnchecked(fnInstanceResetUI_, args, 1);
    }

    void instanceClear() override {
        wasmtime_val_raw_t args[1]{};
        args[0].i32 = 0;
        callUnchecked(fnInstanceClear_, args, 1);
    }

    ::dsp* clone() override {
        auto inst = std::make_unique<WasmDspInstance>(factory_);
        if (sampleRate_ > 0) inst->init(sampleRate_);
        return inst.release();
    }

    void metadata(Meta* m) override {
        factory_->decoder->metadata(m);
    }

    void compute(int count, FAUSTFLOAT** inputs, FAUSTFLOAT** outputs) override {
        for (int pos = 0; pos < count;) {
            const int n = std::min(kMaxWasmBlock, count - pos);
            if (numInputs_ > 0) {
                for (int c = 0; c < numInputs_; ++c) {
                    auto* dst = reinterpret_cast<float*>(
                        memBase_ + inBufBase_ + static_cast<uint32_t>(c * kMaxWasmBlock * sizeof(float)));
                    if (inputs && inputs[c])
                        std::memcpy(dst, inputs[c] + pos, static_cast<size_t>(n) * sizeof(float));
                    else
                        std::memset(dst, 0, static_cast<size_t>(n) * sizeof(float));
                }
            }
            wasmtime_val_raw_t args[4]{};
            args[0].i32 = 0;
            args[1].i32 = n;
            args[2].i32 = numInputs_ > 0 ? static_cast<int32_t>(inPtrTable_) : 0;
            args[3].i32 = numOutputs_ > 0 ? static_cast<int32_t>(outPtrTable_) : 0;
            callUnchecked(fnCompute_, args, 4);

            if (outputs) {
                for (int c = 0; c < numOutputs_; ++c) {
                    if (!outputs[c]) continue;
                    const auto* src = reinterpret_cast<const float*>(
                        memBase_ + outBufBase_ + static_cast<uint32_t>(c * kMaxWasmBlock * sizeof(float)));
                    std::memcpy(outputs[c] + pos, src, static_cast<size_t>(n) * sizeof(float));
                }
            }
            pos += n;
        }
    }

private:
    wasmtime_func_t requireFunc(const char* name) {
        wasmtime_extern_t item{};
        if (!wasmtime_instance_export_get(ctx_, &instance_, name, std::strlen(name), &item) ||
            item.kind != WASMTIME_EXTERN_FUNC)
            throw std::runtime_error(std::string("Missing Faust WASM export: ") + name);
        return item.of.func;
    }

    void callUnchecked(const wasmtime_func_t& fn, wasmtime_val_raw_t* args, size_t len) noexcept {
        wasm_trap_t* trap = nullptr;
        wasmtime_error_t* err = wasmtime_func_call_unchecked(ctx_, &fn, args, len, &trap);
        if (err) {
            static std::atomic<bool> loggedErr{false};
            if (!loggedErr.exchange(true)) {
                std::fprintf(stderr, "[WasmDsp] call error: %s\n", wasmtimeErrorString(err).c_str());
                std::fflush(stderr);
            } else {
                wasmtime_error_delete(err);
            }
        }
        if (trap) {
            static std::atomic<bool> loggedTrap{false};
            if (!loggedTrap.exchange(true)) {
                std::fprintf(stderr, "[WasmDsp] trap: %s\n", trapString(trap).c_str());
                std::fflush(stderr);
            } else {
                wasm_trap_delete(trap);
            }
        }
    }

    std::shared_ptr<WasmFactoryImpl> factory_;
    wasmtime_store_t* store_ = nullptr;
    wasmtime_context_t* ctx_ = nullptr;
    wasmtime_memory_t memory_{};
    wasmtime_instance_t instance_{};
    uint8_t* memBase_ = nullptr;
    size_t memSize_ = 0;
    int numInputs_ = 0;
    int numOutputs_ = 0;
    int dspSize_ = 0;
    int sampleRate_ = 0;
    uint32_t inPtrTable_ = 0;
    uint32_t outPtrTable_ = 0;
    uint32_t inBufBase_ = 0;
    uint32_t outBufBase_ = 0;
    wasmtime_func_t fnInit_{};
    wasmtime_func_t fnInstanceInit_{};
    wasmtime_func_t fnInstanceConstants_{};
    wasmtime_func_t fnInstanceResetUI_{};
    wasmtime_func_t fnInstanceClear_{};
    wasmtime_func_t fnCompute_{};
    wasmtime_func_t fnGetSampleRate_{};
};

} // namespace

WasmFactory::~WasmFactory() = default;
WasmFactory::WasmFactory(WasmFactory&&) noexcept = default;
WasmFactory& WasmFactory::operator=(WasmFactory&&) noexcept = default;

std::unique_ptr<::dsp> WasmFactory::createInstance() const {
    if (!impl) throw std::runtime_error("Empty WASM DSP factory");
    return std::make_unique<WasmDspInstance>(impl);
}

WasmFactory WasmFactory::compile(const std::string& name,
                                 const std::string& checkedSource,
                                 const std::string& faustLibraryDir,
                                 const std::string& cacheDir,
                                 const std::string& cacheKey) {
    wasm_engine_t* engine = sharedWasmEngine();
    auto result = std::make_shared<WasmFactoryImpl>();

    // 1. Check disk cache (.cwasm precompiled Cranelift machine code + .json).
    std::filesystem::path cwasmPath, jsonPath;
    if (!cacheDir.empty() && !cacheKey.empty()) {
        cwasmPath = std::filesystem::path(cacheDir) / ("wasm-" + cacheKey + ".cwasm");
        jsonPath = std::filesystem::path(cacheDir) / ("wasm-" + cacheKey + ".json");
        std::error_code ec;
        if (std::filesystem::is_regular_file(cwasmPath, ec) &&
            std::filesystem::is_regular_file(jsonPath, ec)) {
            std::string cachedJson = readFileBytes(jsonPath);
            if (!cachedJson.empty()) {
                wasmtime_module_t* mod = nullptr;
                auto pathStr = cwasmPath.generic_string();
                if (auto* err = wasmtime_module_deserialize_file(engine, pathStr.c_str(), &mod)) {
                    wasmtime_error_delete(err);
                } else if (mod) {
                    result->module = mod;
                    result->json = std::move(cachedJson);
                }
            }
        }
    }

    // 2. Cache miss -> emit WASM + JSON via libfaust (zero stdout leakage!).
    if (!result->module) {
        static std::mutex auxMutex;
        static std::atomic<uint64_t> counter{0};
        std::string wasmBytes, jsonStr;
        {
            std::lock_guard lock(auxMutex);
            TempDirGuard guard;
            guard.dir = std::filesystem::temp_directory_path() /
                        ("sg-faust-wasm-" + std::to_string(++counter));
            std::filesystem::create_directories(guard.dir);
            const std::string dirStr = guard.dir.generic_string();
            const std::string libStr = std::filesystem::path(faustLibraryDir).generic_string();
            const char* args[] = {
                "-lang", "wasm-ib",
                "-I", libStr.c_str(),
                "-ftz", "2",
                "-O", dirStr.c_str(),
                "-o", "dsp.wasm"
            };
            std::string error;
            const bool ok = generateAuxFilesFromString(name, checkedSource, 10, args, error);
            if (!ok) throw std::runtime_error(error.empty() ? "Failed to compile Faust WASM patch" : error);

            // libfaust buffers its internal output ofstream until the next call; flush cleanly.
            const char* flushArgs[] = {"-lang", "cpp", "-O", dirStr.c_str(), "-o", "flush.cpp"};
            std::string flushErr;
            generateAuxFilesFromString("Flush", "process = _;", 6, flushArgs, flushErr);
            std::fflush(nullptr);

            wasmBytes = readFileBytes(guard.dir / "dsp.wasm");
            jsonStr = readFileBytes(guard.dir / "dsp.json");
        }
        if (wasmBytes.size() < 8 || jsonStr.empty())
            throw std::runtime_error("Faust WASM compiler returned empty artifact");

        wasmtime_module_t* mod = nullptr;
        if (auto* err = wasmtime_module_new(
                engine, reinterpret_cast<const uint8_t*>(wasmBytes.data()), wasmBytes.size(), &mod)) {
            throw std::runtime_error("Wasmtime Cranelift compile failed: " + wasmtimeErrorString(err));
        }
        result->module = mod;
        result->json = std::move(jsonStr);

        // Best-effort save serialized Cranelift machine code + JSON to disk cache.
        if (!cwasmPath.empty()) {
            wasm_byte_vec_t serialized{};
            if (auto* err = wasmtime_module_serialize(result->module, &serialized)) {
                wasmtime_error_delete(err);
            } else {
                writeFileAtomic(cwasmPath, serialized.data, serialized.size);
                writeFileAtomic(jsonPath, result->json.data(), result->json.size());
                wasm_byte_vec_delete(&serialized);
            }
        }
    }

    result->decoder = std::make_unique<JSONUIDecoderReal<float>>(result->json);
    result->numInputs = result->decoder->getNumInputs();
    result->numOutputs = result->decoder->getNumOutputs();
    result->dspSize = result->decoder->getDSPSize();
    return WasmFactory(std::move(result));
}

} // namespace sg
