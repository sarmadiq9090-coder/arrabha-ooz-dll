/*
=== Arrabha: an Oodle-compatible DLL built from the open-source ooz decompressor ===
Copyright (C) 2026, the Arrabha authors. Built on ooz 7.0, Copyright (C) 2016, Powzix (github.com/powzix/ooz).

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <http://www.gnu.org/licenses/>.

SPDX-License-Identifier: GPL-3.0-or-later

The four exports retoc 0.1.5 resolves (repak git 71d0664, oodle_loader/src/lib.rs, Oodle::new) and nothing else.
This is NOT Epic's Oodle: decoding is ooz's Kraken_Decompress (Kraken / Mermaid / Selkie / Leviathan / LZNA /
BitKnit); there is no compressor. Built by build.py (same folder) from ooz's own files at a pinned commit.

* OodleLZ_Decompress: 14 arguments (Oodle 2.9 ABI). Decodes into a PRIVATE buffer (ooz's decoder writes past the
  end of its output: 64 bytes on good data, see SAFE_SPACE in kraken.cpp, and further on a damaged or mis-sized
  block), from a private copy of the input with 64 zero bytes after it, then copies exactly rawLen bytes out.
  Both private buffers are whole pages followed by 1 MiB of reserved, never committed address space, so a write
  run past the end faults at once (caught below) instead of corrupting the heap. Returns rawLen, or 0
  (OODLELZ_FAILED) on any error.
  No shared state: every call allocates its own decoder (retoc decodes on several threads at once).
  fuzzSafe / checkCRC / verbosity / callbacks / decoderMemory are ignored; a dictionary base other than the output
  itself and a thread phase other than "all" (3) are refused. ooz is "not fuzz safe" by its author's words: an
  access violation inside it is caught here and the block fails; use this DLL only in a separate, short-lived process
  (Arrabha: a private copy beside a private retoc, or the sealed helper), never in a long-lived one.
* OodleLZ_Compress: no compressor, returns -1 (what oodle_loader checks; 0 would be taken as an empty block).
* OodleLZ_GetCompressedBufferSizeNeeded: Oodle's documented bound, so a caller's buffer is never too small.
* OodleCore_Plugins_SetPrintf: nothing is ever printed; returns NULL.
*/

#include <windows.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

// ooz kraken.cpp (C++ linkage, byte = unsigned char): bytes written (== dst_len) or -1.
int Kraken_Decompress(const unsigned char *src, size_t src_len, unsigned char *dst, size_t dst_len);

#define ARRABHA_PAD 64          // ooz's SAFE_SPACE: the decoder may touch up to this many bytes past its output
#define GUARD_BYTES (1 << 20)   // reserved, never committed, after each private buffer: an overrun faults there
#define OODLELZ_FAILED 0
#define THREAD_PHASE_ALL 3

// n usable bytes (rounded up to whole pages, zero-filled) followed by GUARD_BYTES of inaccessible address space.
static unsigned char *guarded_alloc(size_t n) {
  SYSTEM_INFO si;
  GetSystemInfo(&si);
  size_t page = si.dwPageSize;
  size_t body = (n + page - 1) / page * page;
  unsigned char *base = (unsigned char *)VirtualAlloc(NULL, body + GUARD_BYTES, MEM_RESERVE, PAGE_NOACCESS);
  if (base == NULL)
    return NULL;
  if (VirtualAlloc(base, body, MEM_COMMIT, PAGE_READWRITE) == NULL) {
    VirtualFree(base, 0, MEM_RELEASE);
    return NULL;
  }
  return base;
}

static void guarded_free(unsigned char *p) {
  if (p != NULL)
    VirtualFree(p, 0, MEM_RELEASE);
}

static int decode_guarded(const unsigned char *src, size_t src_len, unsigned char *dst, size_t dst_len) {
  __try {
    return Kraken_Decompress(src, src_len, dst, dst_len);
  } __except (GetExceptionCode() == EXCEPTION_ACCESS_VIOLATION || GetExceptionCode() == EXCEPTION_IN_PAGE_ERROR
              || GetExceptionCode() == EXCEPTION_INT_DIVIDE_BY_ZERO || GetExceptionCode() == EXCEPTION_ARRAY_BOUNDS_EXCEEDED
              ? EXCEPTION_EXECUTE_HANDLER : EXCEPTION_CONTINUE_SEARCH) {
    return -1;
  }
}

extern "C" intptr_t OodleLZ_Decompress(const void *compBuf, intptr_t compBufSize, void *rawBuf, intptr_t rawLen,
                                       int fuzzSafe, int checkCRC, int verbosity, void *decBufBase,
                                       intptr_t decBufSize, void *fpCallback, void *callbackUserData,
                                       void *decoderMemory, intptr_t decoderMemorySize, int threadPhase) {
  (void)fuzzSafe; (void)checkCRC; (void)verbosity; (void)decBufSize; (void)fpCallback; (void)callbackUserData;
  (void)decoderMemory; (void)decoderMemorySize;
  if (compBuf == NULL || rawBuf == NULL || compBufSize <= 0 || rawLen <= 0)
    return OODLELZ_FAILED;
  if (compBufSize > INT32_MAX - ARRABHA_PAD || rawLen > INT32_MAX - ARRABHA_PAD)
    return OODLELZ_FAILED;
  if (decBufBase != NULL && decBufBase != rawBuf)      // a preset dictionary: ooz cannot use one
    return OODLELZ_FAILED;
  if ((threadPhase & THREAD_PHASE_ALL) != THREAD_PHASE_ALL)
    return OODLELZ_FAILED;

  unsigned char *src = guarded_alloc((size_t)compBufSize + ARRABHA_PAD);
  unsigned char *dst = guarded_alloc((size_t)rawLen + ARRABHA_PAD);
  intptr_t result = OODLELZ_FAILED;
  if (src != NULL && dst != NULL) {
    memcpy(src, compBuf, (size_t)compBufSize);         // the pages after it are already zero
    int got = decode_guarded(src, (size_t)compBufSize, dst, (size_t)rawLen);
    if (got == rawLen) {
      memcpy(rawBuf, dst, (size_t)rawLen);
      result = rawLen;
    }
  }
  guarded_free(src);
  guarded_free(dst);
  return result;
}

extern "C" intptr_t OodleLZ_Compress(int compressor, const void *rawBuf, intptr_t rawLen, void *compBuf, int level,
                                     const void *pOptions, const void *dictionaryBase, const void *lrm,
                                     void *scratchMem, intptr_t scratchSize) {
  (void)compressor; (void)rawBuf; (void)rawLen; (void)compBuf; (void)level; (void)pOptions; (void)dictionaryBase;
  (void)lrm; (void)scratchMem; (void)scratchSize;
  return -1;
}

extern "C" intptr_t OodleLZ_GetCompressedBufferSizeNeeded(int compressor, intptr_t rawSize) {
  (void)compressor;
  if (rawSize < 0)
    rawSize = 0;
  return rawSize + 274 * ((rawSize + 0x3FFFF) / 0x40000);
}

extern "C" void *OodleCore_Plugins_SetPrintf(void *fp_rrRawPrintf) {
  (void)fp_rrRawPrintf;
  return NULL;
}
