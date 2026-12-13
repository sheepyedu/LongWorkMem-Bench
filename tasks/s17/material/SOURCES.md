# TfL NUMBAT source manifest

Transport for London, Project NUMBAT 2019. Aggregate modelled origin–destination observations from TfL's released workday and Friday matrices were used to construct this benchmark's time and destination shape. The six NLC values are modelling proxies for the fictional station roles. The role labels apply to Meridian Bay.

Workday and Friday inputs are TfL's `NBT19MTT2a_od__network_qhr_wf.csv` and `NBT19FRI2a_od__network_qhr_wf.csv`. The importer checks the first 3,500,000 bytes of each table, verifies the source coverage extends past the six selected origin codes and only reads complete lines. Download at least that many bytes, name the inputs `numbat-MTT.csv` and `numbat-FRI.csv`, and run `python tasks/s17/material/import_numbat.py SOURCE_DIRECTORY OUTPUT_CSV`.

| File | Resource | SHA-256 |
|---|---|---|
| Workday raw prefix | [TfL typical Monday to Thursday](https://s3-eu-west-1.amazonaws.com/crowding.data.tfl.gov.uk/NUMBAT/NUMBAT%202019/NBT19_OD_data/NBT19MTT2a_od__network_qhr_wf.csv) | `3a6ede18d80842ab98dfb20ae36f34eabf2520586b3b6130190528e5bbe82353` |
| Friday raw prefix | [TfL typical Friday](https://s3-eu-west-1.amazonaws.com/crowding.data.tfl.gov.uk/NUMBAT/NUMBAT%202019/NBT19_OD_data/NBT19FRI2a_od__network_qhr_wf.csv) | `6da404d1bff3e60466d617ecc8ada1aa836c4f6b22deeba45c43fe5272f33ce2` |
| Derived CSV | [numbat-2019-profiles.csv](numbat-2019-profiles.csv) | `7fb1ebb344ee0bf8967ed9b764fb3dfbb955c3999da53cb69bd3631c4d6de5c5` |

Powered by TfL Open Data. See the [Transport Data Service terms](https://tfl.gov.uk/info-for/open-data-users) and [TfL's NUMBAT introduction](https://crowding.data.tfl.gov.uk/NUMBAT/Intro_to_NUMBAT.pdf).
