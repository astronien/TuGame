# TuGame (ตู้เกม)

แอปรวมเกมสำหรับเครื่อง Android แบบมีจอย เกมจากทุกเครื่องอยู่ในที่เดียว พร้อมปก โลโก้ วิดีโอ และฉากใส่ตลับก่อนเข้าเกม แจกฟรี ไม่มีโฆษณา

[หน้าเว็บ](https://astronien.github.io/TuGame/) · [ดาวน์โหลด](https://github.com/astronien/TuGame/releases/latest) · [English](#english)

## ทำอะไรได้

- เล่นในแอปได้เลย: Game Boy, GBC, GBA, Famicom, Super Famicom, Mega Drive, Master System, Game Gear, 32X, Mega-CD, Saturn, PC Engine, Neo Geo Pocket, WonderSwan, Virtual Boy, Atari 2600, Atari Lynx, PICO-8, Game & Watch และเกมตู้
- เปิดเกมของ PS1, PS2, PSP และเครื่องอื่นด้วยแอปเล่นเกมที่คุณลงไว้
- สูตรโกง เล่นต่อจากจุดที่ค้าง สำรองเซฟ และร้านเกมที่ผู้ทำแจกฟรี
- ค้นหาเกมที่มีคนแปลไทย แพตช์มาจากหน้าเว็บของทีมแปลโดยตรง

## ดาวน์โหลดและติดตั้ง

1. โหลดไฟล์ `.apk` จากหน้า [Releases](https://github.com/astronien/TuGame/releases/latest)
2. เปิดไฟล์แล้วกดติดตั้ง ถ้าเครื่องถาม ให้อนุญาตการติดตั้งจากเบราว์เซอร์
3. เปิดแอปแล้วทำตามหน้าตั้งค่าครั้งแรก

ต้องใช้ Android 11 ขึ้นไป ชิป arm64 ควรมีจอย เกมที่เล่นในแอปต้องใช้ชิป ARMv8.2 (เครื่องตั้งแต่ราวปี 2018) ชิปเก่ากว่านั้นเปิดเกมผ่าน RetroArch แทน
ทดสอบจริงบนเครื่องเดียวคือ Mangmi Pocket Max (Android 13) เครื่องอื่นควรใช้ได้แต่ยังไม่ได้ลอง

## สิ่งที่ไม่มีในแอป

ไม่มีเกม BIOS เฟิร์มแวร์ หรือกุญแจ คุณต้องใช้เกมและไฟล์จากเครื่องของคุณเอง โปรดอย่าขอหรือแจกลิงก์โหลดเกมในหน้านี้

## ฟังก์ชันที่ต้องใช้รูท

แอปใช้ได้โดยไม่ต้องรูท มีแค่รายการนี้ที่ต้องใช้ ดูสถานะเครื่องได้ที่ ตั้งค่า > ฟังก์ชันที่ต้องใช้รูท

| ฟังก์ชัน | ไม่มีรูท |
|---|---|
| เมนูด่วนระหว่างเล่นเกมในแอปอื่น | ใช้ได้กับเกมที่เล่นใน TuGame |
| ความแรงเครื่องแยกแต่ละเกม | ใช้โหมดของเครื่องตามปกติ |
| เก็บจุดที่เล่นค้างของ RetroArch และ DuckStation ตอนสลับเกม | เซฟในเกมเองก่อนสลับ เกมที่เล่นใน TuGame เก็บให้เสมอ |
| ปิดเกมเดิมในแอปอื่นให้เอง | ปิดเองจากหน้าแอปล่าสุดของเครื่อง |
| สำรองเซฟ PS1 (DuckStation), PS2 ที่เก็บในโฟลเดอร์ของแอป และเกมพอร์ต | เซฟของเครื่องอื่นสำรองได้ตามปกติ |
| สูตรโกง PS1 ใน DuckStation | ใส่สูตรเองใน DuckStation |
| ตั้งปุ่มของ DuckStation ให้ตรงกับจอย | ตั้งเองใน DuckStation › Controllers |
| ลงและถอนเกมพอร์ตโดยไม่ต้องยืนยัน | กดยืนยันในหน้าของระบบ |

## อัปเดต

แอปถามหน้าเว็บของ TuGame วันละครั้งว่ามีรุ่นใหม่ไหม โดยไม่ส่งข้อมูลของเครื่องหรือเกม ปิดได้ที่ ตั้งค่า > อัปเดต TuGame
ตอนเปิดร้านเกม แอปถามรายการเกมใหม่ของ Homebrew Hub จากเซิร์ฟเวอร์ของผู้ทำ TuGame ไม่เกินวันละครั้ง ไม่ส่งข้อมูลของคุณเช่นกัน
ถ้าคุณเพิ่มลิงก์ GitHub หรือหน้าเว็บในร้าน แอปอ่านหน้านั้นโดยตรงวันละครั้งเพื่อดูว่ามีเกมใหม่ไหม
ไฟล์ที่โหลดถูกตรวจลายนิ้วมือและกุญแจก่อน แล้วคุณกดยืนยันติดตั้งเอง เซฟและการตั้งค่าอยู่ครบ

## พอร์ตเกม Switch ในเครื่อง (ทดลอง)

แปลงเกม Switch ที่คุณดัมป์จากเครื่องของคุณเอง พร้อมกุญแจของคุณเอง ให้เปิดบน Android โดยไม่ใช้คอม ใช้เครื่องมือจาก nx2android
ฟังก์ชันนี้ยังทดลองอยู่ **ยังไม่เคยพอร์ตเกมจริงจนจบขั้นตอนบนเครื่องพกพา** ตัวเลขเฟรมที่เห็นในแอปมาจากเกมที่พอร์ตด้วยคอม

## แจ้งปัญหา

ในแอป: ตั้งค่า > ส่งรายงานปัญหา จะแสดงข้อความทั้งหมดให้อ่านก่อน ชื่อเกมและที่อยู่ไฟล์ถูกตัดออก ไม่มีอะไรถูกส่งเอง หรือเปิด [Issues](https://github.com/astronien/TuGame/issues) ได้เลย

## สัญญาอนุญาต

แอปใช้งานของหลายโครงการ รายชื่อครบอยู่ใน [THIRD_PARTY.md](open-source/THIRD_PARTY.md) ซอร์สของส่วน GPL, LGPL และ MPL อยู่ใน [open-source](open-source) และไฟล์ `sources.tar.gz` ของแต่ละรุ่น
ไฟล์ [LICENSE](LICENSE) (MIT) ใช้กับงานที่ผู้ทำ TuGame เขียนเองใน repo นี้ ไม่รวมของผู้อื่นใน `open-source`, `assets` และไฟล์ติดตั้ง ซึ่งใช้สัญญาเดิมของแต่ละโครงการ
บางส่วนห้ามใช้เพื่อการค้า จึงห้ามขายแอปนี้หรือแถมไปกับสินค้า ชื่อและโลโก้เครื่องเกมเป็นของเจ้าของแต่ละราย TuGame ไม่เกี่ยวข้องกับผู้ผลิตเครื่องเกม

---

## English

TuGame is a game launcher for Android handhelds with a gamepad. Every system's games sit in one place, with covers, logos, videos and a short scene that puts the cartridge in. Free, no ads.

**What it does.** It plays Game Boy, GBC, GBA, NES, SNES, Mega Drive, Master System, Game Gear, 32X, Mega-CD, Saturn, PC Engine, Neo Geo Pocket, WonderSwan, Virtual Boy, Atari 2600, Atari Lynx, PICO-8, Game & Watch and arcade games by itself. PS1, PS2, PSP and other systems open in the emulator app you have installed. There are cheats, resume points, save backups, and a shop of games their makers give away.

**Download.** Get the `.apk` from [Releases](https://github.com/astronien/TuGame/releases/latest), open it and confirm the installation.

**Requirements.** Android 11 or later, an arm64 chip, a gamepad recommended. Playing inside the app needs an ARMv8.2 chip (devices from about 2018); older chips use RetroArch instead. Tested on one device only, the Mangmi Pocket Max with Android 13.

**Not included.** No games, BIOS files, firmware or keys. Use your own. Please do not ask for or post links to games here.

**Root.** Not needed. These extras use it:

| Feature | Without root |
|---|---|
| Quick menu while playing in another app | works for games played in TuGame |
| Performance level per game | the device's own mode is used |
| Resume points of RetroArch and DuckStation when switching games | save in the game first; games played in TuGame always keep theirs |
| Closing the previous game in another app | close it from the recent apps screen |
| Backing up PS1 saves (DuckStation), PS2 saves kept in the app's folder, ported games | the other systems are backed up as usual |
| PS1 cheats in DuckStation | enter them in DuckStation |
| Matching DuckStation's buttons to the gamepad | set them in DuckStation > Controllers |
| Installing and removing ported games without a prompt | confirm on the system's page |

**Updates.** Once a day the app asks the TuGame page whether a new version exists, and sends nothing about your device or games. You can turn that off in the settings. When you open the shop, at most once a day, the app also asks a server run by the maker of TuGame for new games on Homebrew Hub, and again sends nothing about you. A download is checked against its published hash and the signing key, then you confirm the installation. Saves and settings stay. If you add a GitHub link or a web page in the shop, the app reads it directly once a day to look for new games.

**Porting Switch games on the device (experimental).** It converts games you dumped from your own console, with your own keys, using nx2android. **No real game has been ported from start to finish on a handheld yet.** The frame rates shown in the app come from games ported on a computer.

**Problems.** Settings > Report a problem shows the whole text first, with game names and file paths removed. Nothing is sent by itself. Or open an [issue](https://github.com/astronien/TuGame/issues).

**Licences.** See [THIRD_PARTY.md](open-source/THIRD_PARTY.md) and [open-source](open-source). [LICENSE](LICENSE) (MIT) covers what the maker of TuGame wrote in this repository. Other people's work in `open-source`, `assets` and the app itself keeps its own licence. Some parts forbid commercial use, so this app may not be sold or bundled with a product. Console names and logos belong to their owners; TuGame has no connection with them.
