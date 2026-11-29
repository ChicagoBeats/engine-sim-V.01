#include "PluginEditor.h"

EngineAudioSamplerEditor::EngineAudioSamplerEditor (EngineAudioSamplerProcessor& p)
    : AudioProcessorEditor (&p), proc (p),
      sportAtt (p.apvts, "sport", sportBtn), segAtt (p.apvts, "seglen", seg)
{
    addAndMakeVisible (loadBtn); addAndMakeVisible (sportBtn);
    addAndMakeVisible (seg); addAndMakeVisible (segLabel); addAndMakeVisible (statusLabel);
    seg.setSliderStyle (juce::Slider::LinearHorizontal);
    seg.setTextBoxStyle (juce::Slider::TextBoxRight, false, 60, 20);
    statusLabel.setText (proc.status, juce::dontSendNotification);
    loadBtn.onClick = [this]
    {
        chooser = std::make_unique<juce::FileChooser> ("Choose a sound", juce::File(), "*.wav;*.ogg;*.mp3;*.flac;*.aif;*.aiff");
        chooser->launchAsync (juce::FileBrowserComponent::openMode | juce::FileBrowserComponent::canSelectFiles,
                              [this] (const juce::FileChooser& c) { if (c.getResult().existsAsFile()) load (c.getResult()); });
    };
    setSize (460, 220);
}

void EngineAudioSamplerEditor::load (const juce::File& f)
{
    statusLabel.setText (proc.loadFile (f), juce::dontSendNotification);
}

void EngineAudioSamplerEditor::paint (juce::Graphics& g) { g.fillAll (juce::Colour (0xff15181d)); }

void EngineAudioSamplerEditor::resized()
{
    auto r = getLocalBounds().reduced (14);
    loadBtn.setBounds (r.removeFromTop (36)); r.removeFromTop (10);
    sportBtn.setBounds (r.removeFromTop (28)); r.removeFromTop (10);
    segLabel.setBounds (r.removeFromTop (22));
    seg.setBounds (r.removeFromTop (28)); r.removeFromTop (10);
    statusLabel.setBounds (r);
}
