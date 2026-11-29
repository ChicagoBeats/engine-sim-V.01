cmake_minimum_required(VERSION 3.22)
project(EngineAudioSampler VERSION 0.1.0)

include(FetchContent)
FetchContent_Declare(JUCE
    GIT_REPOSITORY https://github.com/juce-framework/JUCE.git
    GIT_TAG 7.0.12)
FetchContent_MakeAvailable(JUCE)

# One project -> builds BOTH a standalone .exe and a VST3
juce_add_plugin(EngineAudioSampler
    COMPANY_NAME "EngineSimMods"
    IS_SYNTH TRUE
    NEEDS_MIDI_INPUT TRUE
    PLUGIN_MANUFACTURER_CODE Esmd
    PLUGIN_CODE Eas1
    FORMATS Standalone VST3
    PRODUCT_NAME "Engine Audio Sampler")

target_sources(EngineAudioSampler PRIVATE
    Source/PluginProcessor.cpp
    Source/PluginEditor.cpp)

target_compile_definitions(EngineAudioSampler PUBLIC
    JUCE_WEB_BROWSER=0
    JUCE_USE_CURL=0
    JUCE_VST3_CAN_REPLACE_VST2=0
    JUCE_USE_OGGVORBIS=1
    JUCE_USE_MP3AUDIOFORMAT=1)

target_link_libraries(EngineAudioSampler
    PRIVATE juce::juce_audio_utils juce::juce_audio_formats
    PUBLIC juce::juce_recommended_config_flags juce::juce_recommended_lto_flags)
