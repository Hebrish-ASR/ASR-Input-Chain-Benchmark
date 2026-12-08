| Mic | Category | Connection | Sabich-Rolling WER % (95% CI) | Sabich deviation % | Base v2 WER % | Base deviation % | Speech dBFS | SNR dB | 99.5% energy below Hz |
|---|---|---|---|---|---|---|---|---|---|
| Acer OHW325 USB headset | headset (wired) | USB-C | 0.7 (0.0-1.7) | 0.3 | 5.4 | 3.1 | -30.9 | 47.1 | 6304 |
| Audio-Technica AT2020 | studio condenser | XLR via audio interface (Alctron XU-2MK3, 48V phantom) | 0.7 (0.0-1.7) | 0.3 | 6.7 | 4.4 | -20.1 | 34.7 | 7312 |
| Audio-Technica ATR4750-USB | gooseneck | USB | 0.7 (0.0-1.7) | 0.3 | 4.7 | 4.4 | -18.0 | 22.4 | 8056 |
| EKSA H27 | headset (wired) | USB | 0.7 (0.0-1.7) | 0.3 | 9.0 | 7.5 | -25.6 | 41.2 | 5466 |
| EMEET OfficeCore M1A | speakerphone | USB | 0.7 (0.0-1.7) | 0.3 | 4.0 | 5.4 | -22.5 | 65.7 | 2783 |
| Jabra Speak 510 | speakerphone | USB | 0.7 (0.0-1.6) | 0.3 | 5.7 | 4.1 | -17.1 | 30.9 | 3468 |
| OnePlus Nord 3 5G bottom microphone | built-in (phone) | built-in | 0.7 (0.0-1.6) | 0.3 | 5.0 | 3.1 | -17.9 | 34.2 | 3867 |
| UM02 USB conference microphone | conference puck | USB | 0.7 (0.0-1.7) | 0.3 | 5.7 | 4.1 | -22.9 | 17.1 | 3954 |
| Audio-Technica ATR4697-USB | boundary | USB | 1.0 (0.0-2.0) | 0.7 | 4.3 | 4.4 | -25.5 | 14.5 | 3943 |
| Lepist LE2103 | speakerphone | USB | 1.0 (0.0-2.3) | 0.7 | 6.0 | 4.1 | -6.9 | 10.4 | 2806 |
| Maono USB lavalier | lavalier (wired) | USB | 1.0 (0.0-2.0) | 0.7 | 4.7 | 4.7 | -22.2 | 15.2 | 4013 |
| Samson Q2U | handheld dynamic | USB | 1.0 (0.0-2.0) | 0.7 | 6.4 | 5.8 | -18.8 | 21.5 | 5671 |
| UGREEN CM564 USB gooseneck microphone | gooseneck | USB | 1.0 (0.0-2.2) | 0.7 | 6.4 | 6.1 | -25.7 | 29.0 | 6955 |
| Ulanzi WM-10 | lavalier (wireless) | 2.4 GHz wireless to USB-C receiver | 1.0 (0.0-2.6) | 0.7 | 5.4 | 3.4 | -25.2 | 29.8 | 4241 |
| Yealink BH70 | headset (Bluetooth) | Bluetooth via USB dongle (BT50) | 1.0 (0.0-2.2) | 0.7 | 9.7 | 9.2 | -18.4 | 23.6 | 2999 |
| Yealink BH71 Pro | headset (Bluetooth) | Bluetooth direct to laptop (HFP) | 1.0 (0.0-2.0) | 0.7 | 7.4 | 6.8 | -20.6 | 58.0 | 3820 |
| Yealink BH71 Pro | headset (Bluetooth) | Bluetooth via USB dongle (BT51A) | 1.0 (0.0-2.6) | 0.7 | 8.7 | 8.1 | -17.6 | 63.2 | 3486 |
| Saramonic BTW | lavalier (wireless) | Bluetooth direct to laptop | 1.7 (0.0-3.7) | 1.3 | 10.7 | 11.2 | -13.6 | 15.6 | 3046 |
| Audio-Technica ATH-M20x StreamSet | headset (wired) | USB | 2.0 (0.7-3.7) | 1.7 | 6.0 | 4.4 | -17.8 | 45.5 | 4323 |
| Yealink BH70 | headset (Bluetooth) | Bluetooth direct to laptop (HFP) | 3.0 (1.0-5.4) | 2.7 | 8.7 | 7.8 | -16.9 | 39.7 | 3697 |
| Jabra Evolve 30 II | headset (wired) | USB | 4.0 (0.0-11.8) | 3.7 | 9.4 | 8.1 | -32.5 | 44.9 | 5290 |
| Laptop built-in microphone array | built-in (laptop) | built-in | 4.7 (0.3-12.8) | 4.3 | 8.4 | 7.8 | -25.6 | 23.5 | 20736 |
| Audio-Technica AT2020 (extra) | studio condenser | XLR via audio interface | 0.5 (0.0-1.6) | 0.5 | 0.5 | 1.0 | -3.4 | 32.7 | 9632 |
| Audio-Technica AT2020 (extra) | studio condenser | XLR via audio interface | 1.3 (0.3-2.6) | 1.0 | 5.0 | 3.7 | -3.8 | 29.1 | 9679 |
| UM02 USB conference microphone (extra) | conference puck | USB | 19.0 (0.0-60.0) | 19.0 | 19.0 | 19.0 | -23.3 | 17.0 | 4148 |

WER by sentence kind, benchmark mics pooled:

| Kind | Hebrish/Sabich-Rolling | nvidia/parakeet-tdt-0.6b-v2 |
|---|---|---|
| codeswitching | 3.4 | 27.5 |
| developer | 0.8 | 3.2 |
| everyday | 0.2 | 1.2 |
| numbers | 4.4 | 21.4 |
| stress | 4.5 | 5.3 |
