#pragma once
#include <juce_audio_processors/juce_audio_processors.h>
#include <juce_audio_formats/juce_audio_formats.h>
#include <juce_audio_utils/juce_audio_utils.h>

struct SampleSound : public juce::SynthesiserSound
{
    SampleSound (juce::AudioBuffer<float> b, double sr) : data (std::move (b)), rate (sr) {}
    bool appliesToNote (int) override { return true; }
    bool appliesToChannel (int) override { return true; }
    juce::AudioBuffer<float> data;
    double rate;
};

struct SampleVoice : public juce::SynthesiserVoice
{
    bool canPlaySound (juce::SynthesiserSound* s) override { return dynamic_cast<SampleSound*> (s) != nullptr; }
    void startNote (int midi, float vel, juce::SynthesiserSound* s, int) override
    {
        sound = dynamic_cast<SampleSound*> (s);
        pos = 0.0; level = vel;
        ratio = std::pow (2.0, (midi - 60) / 12.0) * sound->rate / getSampleRate();
        releasing = false; gain = 1.0f;
    }
    void stopNote (float, bool allowTail) override
    {
        if (allowTail) releasing = true; else { clearCurrentNote(); sound = nullptr; }
    }
    void pitchWheelMoved (int) override {}
    void controllerMoved (int, int) override {}
    void renderNextBlock (juce::AudioBuffer<float>& out, int start, int num) override
    {
        if (sound == nullptr) return;
        const auto& d = sound->data;
        const int len = d.getNumSamples();
        if (len < 4) return;
        for (int i = 0; i < num; ++i)
        {
            const int i0 = (int) pos, i1 = (i0 + 1) % len;
            const float f = (float) (pos - i0);
            const float s = (d.getSample (0, i0) * (1.0f - f) + d.getSample (0, i1) * f) * level * gain;
            for (int ch = 0; ch < out.getNumChannels(); ++ch) out.addSample (ch, start + i, s);
            pos += ratio; if (pos >= len) pos -= len;          // loops while the note is held
            if (releasing) { gain *= 0.9995f; if (gain < 0.001f) { clearCurrentNote(); sound = nullptr; break; } }
        }
    }
    SampleSound* sound = nullptr;
    double pos = 0, ratio = 1; float level = 1, gain = 1; bool releasing = false;
};

class EngineAudioSamplerProcessor : public juce::AudioProcessor
{
public:
    EngineAudioSamplerProcessor();
    void prepareToPlay (double sr, int) override;
    void releaseResources() override {}
    void processBlock (juce::AudioBuffer<float>&, juce::MidiBuffer&) override;
    juce::AudioProcessorEditor* createEditor() override;
    bool hasEditor() const override { return true; }
    const juce::String getName() const override { return "Engine Audio Sampler"; }
    bool acceptsMidi() const override { return true; }
    bool producesMidi() const override { return false; }
    double getTailLengthSeconds() const override { return 0; }
    int getNumPrograms() override { return 1; }
    int getCurrentProgram() override { return 0; }
    void setCurrentProgram (int) override {}
    const juce::String getProgramName (int) override { return {}; }
    void changeProgramName (int, const juce::String&) override {}
    void getStateInformation (juce::MemoryBlock& d) override;
    void setStateInformation (const void* d, int size) override;

    // Loads wav/ogg/mp3/flac/aiff, finds the best part, makes it playable.
    juce::String loadFile (const juce::File& f);
    juce::AudioProcessorValueTreeState apvts;
    juce::String status { "Drop/load a sound" };

private:
    static juce::AudioProcessorValueTreeState::ParameterLayout layout();
    juce::AudioFormatManager formats;
    juce::Synthesiser synth;
    double gatePhase = 0;
    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (EngineAudioSamplerProcessor)
};
