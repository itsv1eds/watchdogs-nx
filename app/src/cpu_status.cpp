#include <rex/logging/macros.h>

namespace banjo::hot {

void Report() {
  static const bool reported = [] {
    REXLOG_INFO("Watch Dogs uses recompiled guest CPU functions; no handwritten game replacements are installed");
    return true;
  }();
  (void)reported;
}

void ForEachKey(void (*callback)(void*, const char*, bool), void* context) {
  (void)callback;
  (void)context;
}

}

extern "C" const bool g_banjo_store_cards = false;
