# Precompile the exact sources shipped with the workstation. A changed patch
# misses the source lookup and follows the normal editable Faust path.
find_program(FAUST_COMPILER faust HINTS "$ENV{FAUST_ROOT}/bin")
if(FAUST_COMPILER)
 set(stock_dir "${CMAKE_CURRENT_BINARY_DIR}/stock-dsp")
 file(MAKE_DIRECTORY "${stock_dir}")
 file(GLOB stock_patches CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/../patches/*/*.dsp")
 list(APPEND stock_patches "${CMAKE_CURRENT_SOURCE_DIR}/../src/audio/synth.dsp")
 set(stock_includes "")
 set(stock_cases "")
 set(seen_hashes "")
 foreach(source IN LISTS stock_patches)
  file(READ "${source}" code)
  string(SHA256 hash "${code}")
  string(SUBSTRING "${hash}" 0 16 id)
  if(id IN_LIST seen_hashes)
   continue()
  endif()
  list(APPEND seen_hashes "${id}")
  set(class "Stock${id}")
  set(header "${stock_dir}/${class}.h")
  # -it keeps oscillator tables local to each DSP instance. Creating a new
  # rack on another thread must never rewrite tables in a running voice.
  add_custom_command(OUTPUT "${header}" COMMAND "${FAUST_COMPILER}" -lang cpp -it -ftz 1
   -I "${FAUST_STDLIB_DIR}" -cn "${class}" "${source}" -o "${header}"
   DEPENDS "${source}" VERBATIM)
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${source}")
  target_sources(ShallowCore PRIVATE "${header}")
  string(APPEND stock_includes "#include \"${class}.h\"\n")
  string(APPEND stock_cases " if (source == R\"sg(${code})sg\") return []() -> dsp* { return new ${class}; };\n")
 endforeach()
 file(GENERATE OUTPUT "${stock_dir}/StockDsp.cpp" CONTENT
 "#include <faust/dsp/dsp.h>\n#include <faust/gui/UI.h>\n#include <faust/gui/meta.h>\n#include <string_view>\n${stock_includes}\nnamespace sg {\nusing Creator = dsp*(*)();\nCreator stockDsp(std::string_view source) {\n${stock_cases} return nullptr;\n}\n}\n")
 target_sources(ShallowCore PRIVATE "${stock_dir}/StockDsp.cpp")
 target_compile_definitions(ShallowCore PRIVATE SG_STOCK_DSP=1)
endif()
