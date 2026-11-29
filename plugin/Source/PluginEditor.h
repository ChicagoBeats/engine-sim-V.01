#pragma once
#include "PluginProcessor.h"

class EngineAudioSamplerEditor : public juce::AudioProcessorEditor,
                                 public juce::FileDragAndDropTarget
{
public:
    explicit EngineAudioSamplerEditor (EngineAudioSamplerProcessor&);
    void resized() override;
    void paint (juce::Graphics&) override;
    bool isInterestedInFileDrag (const juce::StringArray&) override { return true; }
    void filesDropped (const juce::StringArray& f, int, int) override { if (f.size()) load (juce::File (f[0])); }

private:
    void load (const juce::File&);
    EngineAudioSamplerProcessor& proc;
    juce::TextButton loadBtn { "Load sound (wav / ogg / mp3 / flac)" };
    juce::ToggleButton sportBtn { "Sport Mode (rev-limiter bounce)" };
    juce::Slider seg;
    juce::Label segLabel { {}, "Segment length (s)" }, statusLabel;
    juce::AudioProcessorValueTreeState::ButtonAttachment sportAtt;
    juce::AudioProcessorValueTreeState::SliderAttachment segAtt;
    std::unique_ptr<juce::FileChooser> chooser;
};
