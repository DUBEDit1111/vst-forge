# Canary: the Bug Hunt plugin. One bug per build, picked by CANARY_BUG (0 = clean, 1..14 = bugs).
#   cmake -S . -B build-07 -DCANARY_BUG=7 && cmake --build build-07 --config Release
# scripts/build.ps1 and scripts/build.sh do this for you.
cmake_minimum_required(VERSION 3.25)
project(Canary VERSION 1.0.0 LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")

set(CANARY_BUG 0 CACHE STRING "Which bug this build carries: 0 clean, 1..14")
if(NOT CANARY_BUG MATCHES "^([0-9]|1[0-4])$")
    message(FATAL_ERROR "CANARY_BUG must be 0..14, got '${CANARY_BUG}'")
endif()
math(EXPR BUG "${CANARY_BUG}")
if(BUG LESS 10)
    set(NN "0${BUG}")
else()
    set(NN "${BUG}")
endif()

if(APPLE)
    set(CMAKE_OSX_DEPLOYMENT_TARGET "11.0" CACHE STRING "Minimum macOS version")
    set(CMAKE_OSX_ARCHITECTURES "arm64;x86_64" CACHE STRING "Universal binary")
endif()

# Offline / faster configure: -DFETCHCONTENT_SOURCE_DIR_JUCE=<path to a JUCE 9 checkout>
include(FetchContent)
FetchContent_Declare(JUCE
    GIT_REPOSITORY https://github.com/juce-framework/JUCE.git
    GIT_TAG 9.0.5 GIT_SHALLOW TRUE)
FetchContent_MakeAvailable(JUCE)

# A different plugin code per number (exactly one upper-case letter), so all 15 builds
# can be installed side by side and a host never mistakes one for another.
juce_add_plugin(Canary
    PRODUCT_NAME "Canary ${NN}"
    COMPANY_NAME "VST-FORGE Bug Hunt"
    PLUGIN_MANUFACTURER_CODE Vfbh
    PLUGIN_CODE "C${NN}x"
    FORMATS VST3
    IS_SYNTH FALSE
    NEEDS_MIDI_INPUT FALSE
    VST3_CATEGORIES Fx
    COPY_PLUGIN_AFTER_BUILD FALSE)
target_sources(Canary PRIVATE Source/Canary.cpp)
target_compile_definitions(Canary PUBLIC
    CANARY_BUG_NUMBER=${BUG}
    JUCE_WEB_BROWSER=0
    JUCE_USE_CURL=0
    JUCE_VST3_CAN_REPLACE_VST2=0
    JUCE_MODAL_LOOPS_PERMITTED=0)
target_link_libraries(Canary
    PRIVATE juce::juce_audio_processors
    PUBLIC juce::juce_recommended_config_flags
           juce::juce_recommended_warning_flags)
