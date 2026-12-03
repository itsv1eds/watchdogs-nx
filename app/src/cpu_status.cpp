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

#if defined(__SWITCH__) && !defined(REX_STORE_CARDS_OFF)
extern "C" const bool g_banjo_store_cards = true;
#else
extern "C" const bool g_banjo_store_cards = false;
#endif
