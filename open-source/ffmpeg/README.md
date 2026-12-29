FFmpeg n7.1, unmodified, LGPL-2.1-or-later. Source: https://ffmpeg.org/releases/ffmpeg-7.1.tar.xz (or git tag n7.1 of https://git.ffmpeg.org/ffmpeg.git).
Built with `build-ffmpeg.sh` (no GPL or non-free parts) and Android NDK r27c. In the app it is a separate program, `lib/arm64-v8a/libffmpeg.so`; replace that file and sign the APK again to use your own build.
