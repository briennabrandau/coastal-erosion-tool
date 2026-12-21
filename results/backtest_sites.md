# Backtest on real losses

Pretend it is 1998 or 2002 (the year of the USGS cliff map), before each loss, and predict when the cliff edge reaches the building from its distance and the historic retreat rate. A positive error means the prediction was late. Made by `tools/backtest_sites.py`.

**6 buildings in 2 places.** Measuring to the cliff edge: median error +56 years (middle half +26 to +104); within 10 years for 0 of 6. Measuring to the waterline: median error +86 years.

| Building                      |   Actually lost |   Map year |   Cliff edge then (ft) |   USGS rate (ft/yr) |   Predicted (cliff edge) |   Error (years) |   Waterline then (ft) |   Predicted (waterline) |   Waterline error (years) | Placed by      | Note                              |
|:------------------------------|----------------:|-----------:|-----------------------:|--------------------:|-------------------------:|----------------:|----------------------:|------------------------:|--------------------------:|:---------------|:----------------------------------|
| 310 Esplanade Ave, Pacifica   |            2016 |       1998 |                    310 |                2.1  |                     2146 |             130 |                   271 |                    2127 |                       111 | parcel map     | nan                               |
| 320 Esplanade Ave, Pacifica   |            2016 |       1998 |                    322 |                2.43 |                     2131 |             115 |                   263 |                    2106 |                        90 | parcel map     | nan                               |
| 330 Esplanade Ave, Pacifica   |            2016 |        nan |                    nan |              nan    |                      nan |             nan |                   nan |                     nan |                       nan | parcel map     | no mapped cliff edge within 100 m |
| 6015 Highway 1, Bodega Bay    |            2014 |        nan |                    nan |              nan    |                      nan |             nan |                   nan |                     nan |                       nan | address search | no mapped cliff edge within 100 m |
| 6033 Highway 1, Bodega Bay    |            2014 |        nan |                    nan |              nan    |                      nan |             nan |                   nan |                     nan |                       nan | address search | no mapped cliff edge within 100 m |
| 6741 Del Playa Dr, Isla Vista |            2004 |       1998 |                     26 |                1.38 |                     2017 |              13 |                    56 |                    2039 |                        35 | parcel map     | nan                               |
| 6745 Del Playa Dr, Isla Vista |            2004 |       1998 |                     34 |                0.75 |                     2043 |              39 |                    67 |                    2087 |                        83 | parcel map     | nan                               |
| 6757 Del Playa Dr, Isla Vista |            2004 |       1998 |                     32 |                1.15 |                     2026 |              22 |                    59 |                    2049 |                        45 | parcel map     | nan                               |
| 6653 Del Playa Dr, Isla Vista |            2017 |       1998 |                     39 |                0.43 |                     2089 |              72 |                    62 |                    2144 |                       127 | parcel map     | nan                               |

## Sources

- 310 Esplanade Ave, Pacifica: Apartment building evacuated as unsafe, later demolished (2016). https://www.sfchronicle.com/bayarea/article/Perilous-cliffhangers-of-Pacifica-tell-a-6794785.php
- 320 Esplanade Ave, Pacifica: Apartment building condemned with 310 and 330, later demolished (2016). METHODS.md; City of Pacifica
- 330 Esplanade Ave, Pacifica: Apartment building condemned with 310 and 320, later demolished (2016). METHODS.md; City of Pacifica
- 6015 Highway 1, Bodega Bay: House demolished under an emergency permit (Gleason Beach) (2014). https://permitsonoma.org/residentialdemolitionandroadclosureat6015and6033highway1bodegabay
- 6033 Highway 1, Bodega Bay: House demolished (Gleason Beach) (2014). https://permitsonoma.org/residentialdemolitionandroadclosureat6015and6033highway1bodegabay
- 6741 Del Playa Dr, Isla Vista: County deemed the oceanside building unsafe; tenants evicted (2004). https://dailynexus.com/2004-10-15/county-experts-face-off-at-dp-appeals-hearing/
- 6745 Del Playa Dr, Isla Vista: County deemed the oceanside building unsafe; tenants evicted (2004). https://dailynexus.com/2004-10-15/county-experts-face-off-at-dp-appeals-hearing/
- 6757 Del Playa Dr, Isla Vista: County deemed the oceanside building unsafe; tenants evicted (later red-tagged again, 2017) (2004). https://dailynexus.com/2004-10-15/county-experts-face-off-at-dp-appeals-hearing/
- 6653 Del Playa Dr, Isla Vista: Bluff collapse; four ocean-facing units red-tagged for demolition (2017). https://dailynexus.com/?p=75245
