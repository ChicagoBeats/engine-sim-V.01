#include "PluginProcessor.h"
#include "PluginEditor.h"
#include "BestPart.h"

juce::AudioProcessorValueTreeState::ParameterLayout EngineAudioSamplerProcessor::layout()
{
    std::vector<std::unique_ptr<juce::RangedAudioParameter>> p;
    p.push_back (std::make_unique<juce::AudioParameterBool> ("sport", "Sport Mode", false));
    p.push_back (std::make_unique<juce::AudioParameterFloat> ("seglen", "Segment (s)",
                 juce::NormalisableRange<float> (0.15f, 3.0f), 0.5f));
    return { p.begin(), p.end() };
}

EngineAudioSamplerProcessor::EngineAudioSamplerProcessor()
    : AudioProcessor (BusesProperties().withOutput ("Output", juce::AudioChannelSet::stereo(), true)),
      apvts (*this, nullptr, "STATE", layout())
{
    formats.registerBasicFormats();               // wav, aiff, flac, ogg, mp3 (see CMake defines)
    for (int i = 0; i < 8; ++i) synth.addVoice (new SampleVoice());
}

void EngineAudioSamplerProcessor::prepareToPlay (double sr, int)
{
    synth.setCurrentPlaybackSampleRate (sr);
}

juce::String EngineAudioSamplerProcessor::loadFile (const juce::File& f)
{
    std::unique_ptr<juce::AudioFormatReader> r (formats.createReaderFor (f));
    if (r == nullptr)
    {
        status = "Can't read " + f.getFileName() + " (mp4: extract audio first, e.g. ffmpeg)";
        return status;
    }
    const int maxLen = (int) std::min<juce::int64> (r->lengthInSamples, (juce::int64) (r->sampleRate * 60));
    juce::AudioBuffer<float> tmp ((int) r->numChannels, maxLen);
    r->read (&tmp, 0, maxLen, 0, true, true);

    std::vector<float> mono ((size_t) maxLen, 0.0f);
    for (int i = 0; i < maxLen; ++i)
    {
        float s = 0; for (int c = 0; c < tmp.getNumChannels(); ++c) s += tmp.getSample (c, i);
        mono[(size_t) i] = s / (float) tmp.getNumChannels();
    }

    const double len = apvts.getRawParameterValue ("seglen")->load();
    const int start = BestPart::findStart (mono, r->sampleRate, len);
    const int L = std::min (maxLen - start, (int) (len * r->sampleRate));

    juce::AudioBuffer<float> seg (1, L);
    for (int i = 0; i < L; ++i) seg.setSample (0, i, mono[(size_t) (start + i)]);
    const int xf = std::min (L / 4, (int) (0.02 * r->sampleRate));      // crossfade -> seamless loop
    for (int i = 0; i < xf; ++i)
    {
        const float t = (float) i / (float) xf;
        seg.setSample (0, i, seg.getSample (0, i) * t + seg.getSample (0, L - xf + i) * (1.0f - t));
    }
    seg.setSize (1, L - xf, true);
    seg.applyGain (0.89f / std::max (0.0001f, seg.getMagnitude (0, seg.getNumSamples())));

    synth.clearSounds();
    synth.addSound (new SampleSound (std::move (seg), r->sampleRate));
    status = juce::String::formatted ("%s: best part %.2f s - %.2f s", f.getFileName().toRawUTF8(),
                                      start / r->sampleRate, (start + L) / r->sampleRate);
    return status;
}

void EngineAudioSamplerProcessor::processBlock (juce::AudioBuffer<float>& b, juce::MidiBuffer& m)
{
    juce::ScopedNoDenormals nd;
    b.clear();
    synth.renderNextBlock (b, m, 0, b.getNumSamples());

    // SPORT MODE: Forza-style limiter bounce = rapid cuts (~60 ms off every ~150 ms)
    if (apvts.getRawParameterValue ("sport")->load() > 0.5f)
    {
        const double sr = getSampleRate();
        for (int i = 0; i < b.getNumSamples(); ++i)
        {
            const float g = gatePhase < 0.060 ? 0.0f : 1.0f;
            for (int ch = 0; ch < b.getNumChannels(); ++ch) b.getWritePointer (ch)[i] *= g;
            gatePhase += 1.0 / sr; if (gatePhase > 0.150) gatePhase = 0;
        }
    }
}

juce::AudioProcessorEditor* EngineAudioSamplerProcessor::createEditor() { return new EngineAudioSamplerEditor (*this); }

void EngineAudioSamplerProcessor::getStateInformation (juce::MemoryBlock& d)
{
    if (auto xml = apvts.copyState().createXml()) copyXmlToBinary (*xml, d);
}
void EngineAudioSamplerProcessor::setStateInformation (const void* d, int size)
{
    if (auto xml = getXmlFromBinary (d, size)) apvts.replaceState (juce::ValueTree::fromXml (*xml));
}

juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter() { return new EngineAudioSamplerProcessor(); }
