# Rail's constant, fitted on trains running today

Written by `study/calibrate.py`. Access 25 and 20 minutes, US fares, a 30-minute wait. Riders observed are the 2022 survey's (thin on small corridors), and Brightline's 2024.

**Constant +1.10 at 300 km and beyond, falling 4.1 per log of distance below it.** Typical miss 1.9 times. Leaving out one corridor at a time, the constant runs from +1.00 to +1.35 and the slope from 3.9 to 4.5. The sensitivities move the constant by two standard errors: 0.42 either way.

| Setting | Average predicted / actual | Typical miss |
|---|---|---|
| Fitted | 1.06 | 1.9x |
| Texas Transit's (0.46, 4.4) | 0.44 | 3.0x |
| This study's first (0.46, 2.55) | 1.08 | 2.4x |

| Corridor | km | Train today, minutes | Riders a day | Predicted |
|---|---|---|---|---|
| Chicago - Milwaukee | 133 | 90 | 546 | 726 |
| Los Angeles - San Diego | 156 | 175 | 591 | 2,122 |
| Seattle - Portland | 228 | 205 | 1,800 | 801 |
| Chicago - St. Louis | 417 | 290 | 977 | 1,448 |
| Chicago - Detroit | 392 | 315 | 913 | 651 |
| Boston - Portland ME | 136 | 150 | 741 | 395 |
| Philadelphia - Harrisburg | 151 | 105 | 484 | 468 |
| New York - Albany | 223 | 150 | 1,900 | 2,484 |
| Charlotte - Raleigh | 206 | 190 | 817 | 586 |
| San Francisco - Sacramento | 123 | 120 | 492 | 797 |
| Washington - Richmond | 149 | 150 | 1,347 | 549 |
| Miami - Orlando (Brightline) | 297 | 210 | 4,110 | 10,955 |
