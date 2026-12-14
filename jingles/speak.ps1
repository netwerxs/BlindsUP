param([string]$Out)
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(44100, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
1..50 | ForEach-Object { $s.SetOutputToWaveFile("$Out\say$_.wav", $f); $s.Speak("Number $_") }
$s.Dispose()
