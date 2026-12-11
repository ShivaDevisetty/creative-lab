# Synthetic speech fixture: Windows System.Speech renders known text with known pauses and
# records each word's audio start offset as ground truth. Output is synthetic; keep it out of Git.
param([Parameter(Mandatory)][string]$Spec, [Parameter(Mandatory)][string]$Wav, [Parameter(Mandatory)][string]$Words)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$lines = Get-Content -Raw -Encoding UTF8 $Spec | ConvertFrom-Json
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$synth.Rate = 0
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$synth.SetOutputToWaveFile($Wav, $format)
$prompt = New-Object System.Speech.Synthesis.PromptBuilder
foreach ($line in $lines) {
  $prompt.AppendText([string]$line.text)
  $prompt.AppendBreak([TimeSpan]::FromMilliseconds([int]$line.pause_ms))
}
$events = New-Object System.Collections.ArrayList
$handler = Register-ObjectEvent -InputObject $synth -EventName SpeakProgress -Action {
  [void]$Event.MessageData.Add([pscustomobject]@{ word = $EventArgs.Text; start = $EventArgs.AudioPosition.TotalSeconds; char = $EventArgs.CharacterPosition })
} -MessageData $events
$synth.Speak($prompt)
Start-Sleep -Milliseconds 300
Unregister-Event -SourceIdentifier $handler.Name
$synth.Dispose()
$events | ConvertTo-Json -Depth 3 | Set-Content -Encoding UTF8 $Words
