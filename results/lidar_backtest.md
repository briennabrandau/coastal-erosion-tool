# Backtest with the 1998 lidar

Pretend it is April 1998. Each building's distance to the cliff top is found in the 1998 NASA/NOAA/USGS lidar survey with the tool's own edge finder, then the year lost is predicted from the USGS historic retreat rate. Positive error = predicted late. Made by `tools/lidar_backtest.py`.


| Building                      |   Actually lost | Placed by      |   Laser points nearby | Note                                                     |
|:------------------------------|----------------:|:---------------|----------------------:|:---------------------------------------------------------|
| 310 Esplanade Ave, Pacifica   |            2016 | parcel map     |                     0 | no sea cliff found in the 1998 lidar (gaps, or no cliff) |
| 320 Esplanade Ave, Pacifica   |            2010 | parcel map     |                     0 | no sea cliff found in the 1998 lidar (gaps, or no cliff) |
| 330 Esplanade Ave, Pacifica   |            2010 | parcel map     |                     0 | no sea cliff found in the 1998 lidar (gaps, or no cliff) |
| 6015 Highway 1, Bodega Bay    |            2014 | address search |                     0 | no sea cliff found in the 1998 lidar (gaps, or no cliff) |
| 6033 Highway 1, Bodega Bay    |            2014 | address search |                     0 | no sea cliff found in the 1998 lidar (gaps, or no cliff) |
| 6741 Del Playa Dr, Isla Vista |            2004 | parcel map     |                     0 | no sea cliff found in the 1998 lidar (gaps, or no cliff) |
| 6745 Del Playa Dr, Isla Vista |            2004 | parcel map     |                     0 | no sea cliff found in the 1998 lidar (gaps, or no cliff) |
| 6757 Del Playa Dr, Isla Vista |            2004 | parcel map     |                     0 | no sea cliff found in the 1998 lidar (gaps, or no cliff) |
| 6653 Del Playa Dr, Isla Vista |            2017 | parcel map     |                     0 | no sea cliff found in the 1998 lidar (gaps, or no cliff) |
