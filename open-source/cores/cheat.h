// สูตรโกงของตัวเล่นในแอป แยกจาก emu.cpp เพื่อให้ทดสอบบนคอมได้ (tools/emu/test) จึงไม่มีส่วนที่ขึ้นกับ Android
//
// สูตรมีสองแบบ: รหัสที่แกนอ่านเอง (retro_cheat_set) กับการเขียนแรมของเครื่องตรงๆ ทุกเฟรม (poke)
// แบบหลังใช้เมื่อแกนไม่มีระบบสูตรหรือทำผิด ผลลัพธ์เลือกมาแล้วจาก Codes.kt ที่นี่ทำตามอย่างเดียว
#pragma once
#include <algorithm>
#include <cstdint>
#include <string>
#include <vector>

#include "libretro.h"

struct Cheats {
    /** ช่องของ [raw] ต่อหนึ่งข้อ: ที่อยู่ ค่า ขนาดเป็นไบต์ (0 = แก้เฉพาะบิตใน mask) mask, op | ที่เก็บ << 8 | big endian << 16, จำนวนครั้ง เลื่อนที่อยู่ เลื่อนค่า */
    static constexpr size_t STEP = 8;
    enum Op { SET = 1, ADD = 2, SUB = 3 };
    /** LIST = แรมทุกช่วงต่อกันแบบที่ RetroArch นับ, RAM = แรมหลักของแกน, SWAP = แรมหลักที่แกนเก็บสลับไบต์ทีละ 16 บิต (Mega Drive), SAVE = แรมในตลับ */
    enum Where { LIST = 0, RAM = 1, SWAP = 2, SAVE = 3 };
    struct Part { uint8_t *p; size_t n; };
    std::vector<Part> list; std::vector<uint32_t> pokes; std::vector<std::string> codes;

    /** RETRO_ENVIRONMENT_SET_MEMORY_MAPS แกนเรียกซ้ำได้เมื่อที่อยู่เปลี่ยน */
    void maps(const retro_memory_map *m) {
        list.clear(); if (!m) return;
        for (unsigned i = 0; i < m->num_descriptors; i++) { auto &d = m->descriptors[i]; if ((d.flags & RETRO_MEMDESC_SYSTEM_RAM) && d.ptr && d.len) list.push_back({(uint8_t *)d.ptr + d.offset, d.len}); }
    }

    /** ใช้สูตรชุดนี้แทนชุดเดิมทั้งหมด [C] มี cheat_reset กับ cheat_set */
    template <class C> void set(C &c, const std::vector<std::string> &v, const int32_t *raw, size_t n) {
        codes = v; pokes.assign(raw, raw + n / STEP * STEP); send(c);
    }
    /** ส่งรหัสให้แกนอีกครั้ง แกนเรียงตามลำดับและต้องไม่ข้ามเลข */
    template <class C> void send(C &c) { c.cheat_reset(); for (size_t i = 0; i < codes.size(); i++) c.cheat_set((unsigned)i, true, codes[i].c_str()); }

    /** เขียนแรมหนึ่งรอบ เรียกหลังคำนวณเฟรม */
    template <class C> void poke(C &c) {
        if (pokes.empty()) return;
        Part ram{(uint8_t *)c.get_memory_data(RETRO_MEMORY_SYSTEM_RAM), c.get_memory_size(RETRO_MEMORY_SYSTEM_RAM)}, save{};
        for (size_t i = 0; i < pokes.size(); i += STEP) {
            const uint32_t *p = &pokes[i], size = p[2], mask = p[3], op = p[4] & 0xff, where = p[4] >> 8 & 0xff; const bool big = p[4] >> 16 & 1; uint32_t at = p[0], v = p[1];
            if (where == SAVE && !save.p) save = {(uint8_t *)c.get_memory_data(RETRO_MEMORY_SAVE_RAM), c.get_memory_size(RETRO_MEMORY_SAVE_RAM)};
            auto cell = [&](uint32_t a) -> uint8_t * {
                if (where == SWAP) a ^= 1;
                if (where == LIST && !list.empty()) { for (auto &r : list) { if (a < r.n) return r.p + a; a -= (uint32_t)r.n; } return nullptr; }
                const Part &r = where == SAVE ? save : ram; return r.p && a < r.n ? r.p + a : nullptr; };
            for (uint32_t k = 0; k < std::clamp(p[5], 1u, 4096u); k++, at += p[6], v += p[7]) {
                if (!size) { if (uint8_t *m = cell(at)) *m = (uint8_t)((*m & ~mask) | (v & mask)); continue; }
                if (size > 4 || !cell(at) || !cell(at + size - 1)) continue;
                uint32_t now = 0, w = v; auto shift = [&](uint32_t b) { return 8 * (big ? size - 1 - b : b); };
                if (op != SET) { for (uint32_t b = 0; b < size; b++) now |= (uint32_t)*cell(at + b) << shift(b); w = op == ADD ? now + v : now - v; }
                for (uint32_t b = 0; b < size; b++) *cell(at + b) = (uint8_t)(w >> shift(b));
            }
        }
    }
};
