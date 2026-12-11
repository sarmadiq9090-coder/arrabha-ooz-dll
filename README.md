# arrabha-ooz-dll

**English** · [العربية](#العربية)

`oo2core_9_win64.dll` for [Arrabha (عرّبها)](https://github.com/sarmadiq9090-coder/arrabha-releases): an
Oodle-compatible **decompress-only** DLL built from the open-source
[ooz](https://github.com/powzix/ooz) 7.0 decoder by Powzix, plus a small shim that exports the four functions
[retoc](https://github.com/trumank/retoc) 0.1.5 looks up. Arrabha uses it only to read Unreal Engine IoStore
containers of games that do not ship an Oodle DLL of their own.

**This is not Epic Games' Oodle.** It contains no Epic code and no compressor (`OodleLZ_Compress` returns -1).
Decoding is ooz's `Kraken_Decompress` (Kraken / Mermaid / Selkie / Leviathan / LZNA / BitKnit).

Licence: **GPL-3.0-or-later** (ooz: the header of `kraken.cpp`; our shim and build script: their headers). The full
licence text is in [`COPYING`](COPYING). This repository is the complete corresponding source of the DLL.

## What is here

| Path | What |
|---|---|
| `tools/ooz_dll/build.py` | the build script (Python 3, standard library only) |
| `tools/ooz_dll/oodle_shim.cpp`, `oodle_shim.def` | our shim: the four exports |
| `ooz-src/` | ooz's own files, unchanged, at commit [`05038060aa68f9187ae9923b2388ca8db40e58d1`](https://github.com/powzix/ooz/tree/05038060aa68f9187ae9923b2388ca8db40e58d1) (= tag `v7.0`); their sha256 in `ooz-src/SHA256SUMS` and pinned in `build.py` |
| `COPYING` | GNU General Public License v3 |

The DLL itself is the asset of release **`v7.0-1`**, not a file in the tree.

| File | Bytes | sha256 |
|---|---|---|
| `oo2core_9_win64.dll` | 167,424 | `924a179e25f97c5aa5de710c2c3dcd39f7a6b5a2c261888cc03481e90d415739` |

Arrabha downloads it from that release only when it has exactly this size and sha256, and refuses any other file.

## Verify a download

```powershell
Get-FileHash .\oo2core_9_win64.dll -Algorithm SHA256
```

The hash must be `924A179E25F97C5AA5DE710C2C3DCD39F7A6B5A2C261888CC03481E90D415739`.

## Rebuild it (the same bytes)

Needs Windows, Python 3 and the free **Microsoft C++ Build Tools 2022** with exactly MSVC **14.44.35207**
(`cl` 19.44.35229) and Windows SDK **10.0.26100.0** (another compiler gives other bytes; the script refuses it).

```powershell
python tools\ooz_dll\build.py --sources ooz-src --work C:\temp\ooz-build
```

(Without `--sources` the script fetches the same five files from github.com/powzix/ooz at the pinned commit.) It
checks every source file's sha256, compiles with `/MT /O2 /Brepro` (no time stamps), checks the DLL (exactly the four
exports, imports from `KERNEL32.dll` only, ooz's own loader of Epic's DLL removed) and compares its sha256 with the
one above. Exit code 0 and `OK: equal to the pinned sha256` = the same bytes as the release.

---

## العربية

مكتبة `oo2core_9_win64.dll` لبرنامج **عرّبها**: مكتبة متوافقة مع Oodle **لفكّ الضغط فقط**، مبنية من شيفرة فكّ الضغط
المفتوحة [ooz](https://github.com/powzix/ooz) 7.0 (لمؤلفها Powzix) مع طبقة صغيرة منّا تصدّر الدوال الأربع التي تطلبها أداة
retoc 0.1.5. يستعملها عرّبها لقراءة حاويات IoStore في ألعاب Unreal التي لا تحمل مكتبة Oodle خاصة بها، ولا شيء غير ذلك.

**هذه ليست مكتبة Oodle من Epic Games.** لا تحوي شيئاً من شيفرة Epic، ولا تضغط شيئاً (`OodleLZ_Compress` تُرجع -1).

الرخصة: **GPL-3.0-or-later**، ونصّها الكامل في الملف [`COPYING`](COPYING). هذا المستودع هو الشيفرة المصدرية الكاملة للمكتبة.

- `tools/ooz_dll/build.py`: سكربت البناء. `tools/ooz_dll/oodle_shim.cpp` و`oodle_shim.def`: طبقتنا.
- `ooz-src/`: ملفات ooz الأصلية دون تعديل عند الإيداع `05038060` (الوسم `v7.0`)، وبصماتها في `ooz-src/SHA256SUMS`.
- المكتبة نفسها ملف مرفق بالإصدار **`v7.0-1`**: حجمها 167,424 بايت، وبصمتها sha256:
  `924a179e25f97c5aa5de710c2c3dcd39f7a6b5a2c261888cc03481e90d415739`.
  لا يقبل عرّبها غير هذا الملف بهذا الحجم وهذه البصمة.

**التحقق من الملف:** في PowerShell اكتب `Get-FileHash .\oo2core_9_win64.dll -Algorithm SHA256` ويجب أن تظهر البصمة أعلاه.

**إعادة البناء (البايتات نفسها):** تحتاج Windows وPython 3 وأدوات Microsoft C++ Build Tools 2022 المجانية بالإصدار
MSVC 14.44.35207 وWindows SDK 10.0.26100.0، ثم:
`python tools\ooz_dll\build.py --sources ooz-src --work C:\temp\ooz-build`
فإن انتهى بـ `OK: equal to the pinned sha256` فالمكتبة التي بنيتها هي نفسها مكتبة الإصدار.
