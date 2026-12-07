// Canary: a small stereo effect with deliberate bugs, for the Bug Hunt (course module 12).
// Each build carries exactly one bug, picked by a number at build time, so a student can
// install several side by side ("Canary 01" ... "Canary 14") and hunt them one at a time.
// "Canary 00" is clean: the control.
//
//   scriptsuild.ps1 -Bug 7        (Windows)      scripts/build.sh 7        (macOS)
//
// Which number is which bug is in ../ANSWERS.md. Do not read it before you hunt.
// The output is hard-limited to 0 dBFS so a runaway bug cannot blow up speakers or ears;
// NaN still passes through (it is one of the bugs). Start with the DAW fader down.
#include <juce_audio_processors/juce_audio_processors.h>

#include <cmath>
#include <vector>

namespace
{
#ifndef CANARY_BUG_NUMBER
 #define CANARY_BUG_NUMBER 0
#endif

// The number -> bug table. The order is shuffled on purpose: the number says nothing.
juce::String bug()
{
    static const char* const table[] = { "none",
        "block_drift", "forgets", "bypass_click", "nan_small", "creep", "shared", "silent_high",
        "stale_reset", "bypass_silent", "rate_memory", "runaway", "state_samples", "denormal", "bypass_ignored" };
    static_assert (sizeof (table) / sizeof (table[0]) == 15, "one clean build and 14 bugs");
    static_assert (CANARY_BUG_NUMBER >= 0 && CANARY_BUG_NUMBER <= 14, "CANARY_BUG_NUMBER must be 0..14");
    return table[CANARY_BUG_NUMBER];
}

float sharedMemory = 0.0f;   // the "shared" bug: every instance reads and writes it
} // namespace

class Canary final : public juce::AudioProcessor
{
public:
    Canary()
        : AudioProcessor (BusesProperties().withInput ("In", juce::AudioChannelSet::stereo())
                                           .withOutput ("Out", juce::AudioChannelSet::stereo())),
          mode (bug()),
          state (*this, nullptr, "CANARY",
                 { std::make_unique<juce::AudioParameterBool> (juce::ParameterID { "bypass", 1 }, "Bypass", false),
                   std::make_unique<juce::AudioParameterFloat> (juce::ParameterID { "gain", 1 }, "Gain", 0.0f, 1.0f, 0.5f),
                   std::make_unique<juce::AudioParameterChoice> (juce::ParameterID { "shape", 1 }, "Shape",
                                                                 juce::StringArray { "Clean", "Soft", "Hard" }, 0) })
    {
        gain = state.getRawParameterValue ("gain");
        // Part of the saved state, like most real plugins' own bypass: a host
        // check that leaves it On shows up as a restore that plays dry.
        bypass = dynamic_cast<juce::AudioParameterBool*> (state.getParameter ("bypass"));
    }

    const juce::String getName() const override { return JucePlugin_Name; }
    bool acceptsMidi() const override { return false; }
    bool producesMidi() const override { return false; }
    double getTailLengthSeconds() const override { return 0.0; }
    int getNumPrograms() override { return 1; }
    int getCurrentProgram() override { return 0; }
    void setCurrentProgram (int) override {}
    const juce::String getProgramName (int) override { return {}; }
    void changeProgramName (int, const juce::String&) override {}
    bool hasEditor() const override { return false; }
    juce::AudioProcessorEditor* createEditor() override { return nullptr; }

    void prepareToPlay (double sr, int) override
    {
        if (firstRate == 0.0) firstRate = sr;
        rate = sr;
        feedback = 0.0f;
        echo.resize ((size_t) sr, 0.0f);   // resize keeps old contents: stale_reset clears nothing
        if (mode != "stale_reset") std::fill (echo.begin(), echo.end(), 0.0f);
        echoPos = 0;
        bypassMix = bypass->get() ? 1.0f : 0.0f;
    }
    void releaseResources() override {}

    void processBlock (juce::AudioBuffer<float>& buffer, juce::MidiBuffer&) override
    {
        juce::ScopedNoDenormals noDenormals;
        // A plugin that declares its own bypass parameter is handed every
        // block through processBlock and must honour bypass itself: here by
        // crossfading to the input over 10 ms ("bypass_click" jumps instead).
        const float bypassTarget = bypass->get() && mode != "bypass_ignored" ? 1.0f : 0.0f;
        const float bypassStep = mode == "bypass_click" ? 1.0f : (float) (1.0 / (0.010 * rate));
        const int n = buffer.getNumSamples();
        float g = gain->load();
        if (mode == "block_drift") g *= (float) n / 512.0f;
        if (mode == "rate_memory" && rate != firstRate) rateSeen = true;
        if (mode == "rate_memory" && rateSeen) g *= 1.4f;   // +2.9 dB for good once another rate was seen
        if (mode == "creep") { g *= creep; creep = std::min (2.0f, creep + 0.0005f * (float) n / 512.0f); }
        if (mode == "state_samples" && ! soundLoaded) g = 0.0f;

        bool silentIn = true;
        const float mixStart = bypassMix;
        for (int c = 0; c < buffer.getNumChannels(); ++c)
        {
            auto* d = buffer.getWritePointer (c);
            float m = mixStart;
            for (int i = 0; i < n; ++i)
            {
                silentIn = silentIn && d[i] == 0.0f;
                const float x = d[i];
                m = bypassTarget > m ? std::min (bypassTarget, m + bypassStep) : std::max (bypassTarget, m - bypassStep);
                float y = d[i] * g;
                if (mode == "shared") { y += 0.5f * sharedMemory; sharedMemory = d[i]; }
                if (mode == "runaway") { feedback = feedback * 1.001f + std::abs (d[i]) * 0.01f + 1.0e-3f; y += feedback; }
                if (mode == "nan_small" && n < 8) y = std::numeric_limits<float>::quiet_NaN();
                if (mode == "silent_high" && rate > 100000.0) y = 0.0f;
                if (mode == "stale_reset" && c == 0 && ! echo.empty())
                {
                    y += 0.5f * echo[echoPos];
                    echo[echoPos] = d[i];
                    echoPos = (echoPos + 1) % echo.size();
                }
                const float bypassed = mode == "bypass_silent" ? 0.0f : x;
                const float out = m >= 1.0f ? bypassed : y + m * (bypassed - y);
                // safety ceiling at 0 dBFS; NaN is not clamped (comparisons with NaN are false)
                d[i] = out > 1.0f ? 1.0f : (out < -1.0f ? -1.0f : out);
            }
            bypassMix = m;
        }
        if (mode == "denormal" && silentIn)
        {
            volatile double sink = 0.0;
            for (int k = 0; k < n * 400; ++k) sink = sink + std::sin ((double) k);
        }
    }

    juce::AudioProcessorParameter* getBypassParameter() const override { return bypass; }

    void getStateInformation (juce::MemoryBlock& dest) override
    {
        if (mode == "forgets") return;
        auto xml = state.copyState().createXml();
        if (mode != "state_samples") xml->setAttribute ("sound", 1);
        copyXmlToBinary (*xml, dest);
    }

    void setStateInformation (const void* data, int size) override
    {
        if (auto xml = getXmlFromBinary (data, size))
        {
            soundLoaded = xml->getIntAttribute ("sound", 0) == 1;
            state.replaceState (juce::ValueTree::fromXml (*xml));
        }
    }

private:
    juce::String mode;
    juce::AudioProcessorValueTreeState state;
    std::atomic<float>* gain = nullptr;
    juce::AudioParameterBool* bypass = nullptr;
    double rate = 48000.0;
    float feedback = 0.0f;
    float bypassMix = 0.0f;   // 0 = processed, 1 = input only
    bool soundLoaded = true;
    double firstRate = 0.0;
    float creep = 1.0f;   // "creep": never reset
    bool rateSeen = false;
    std::vector<float> echo;
    size_t echoPos = 0;   // "state_samples": a restore that forgets the sound
};

juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter() { return new Canary(); }
