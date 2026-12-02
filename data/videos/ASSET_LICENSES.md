# Sample videos

No third-party videos or model weights are distributed in this archive. Default synthetic videos are generated locally by `scripts/generate_test_videos.py` using FFmpeg testsrc2; they are test patterns, not model accuracy data.

`python3 scripts/download_sample_videos.py --demo-set` obtains two optional real-world clips and transcodes them to H.264 without audio. Source pages (license verified from the page; download not tested in this environment):

- Cameras 001/003: **People waiting to cross the street**, Amada44, CC BY-SA 3.0, https://commons.wikimedia.org/wiki/File:People_waiting_to_cross_the_street.webm ; license https://creativecommons.org/licenses/by-sa/3.0/ . Share adapted video under same or compatible license if distributing.
- Cameras 002/004: **Street traffic**, Editor (YouTube), CC BY 3.0, https://commons.wikimedia.org/wiki/File:Street_traffic.webm ; license https://creativecommons.org/licenses/by/3.0/ .

Transcoding and audio removal are modifications; the downloader writes attribution and source in adjacent `.license.txt` files. For other footage record author, source, permission/license and changes. Use authorized footage and respect privacy; do not use synthetic clips as evidence of detection accuracy.
