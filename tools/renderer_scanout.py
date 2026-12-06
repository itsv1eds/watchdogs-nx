from pathlib import Path


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Scanout adaptation target not found: ' + old[:90])
    return text.replace(old, new)


def adapt_scanout(text, relative):
    if relative == Path('render/textures.h'):
        old = 'HostTexture *FindHostTextureLocked(u32 texture_va);'
        text = replace_once(text, old, old + '''
HostTexture *FindPresentTextureLocked(u32 texture_va, const TextureFetch &fetch);
uint32_t PresentTextureSlotLocked(HostTexture &texture, const TextureFetch &fetch);
plume::RenderTextureViewDesc PresentTextureViewLocked(const HostTexture &texture, const TextureFetch &fetch);
''')
    elif relative == Path('render/textures.cpp'):
        old = '''HostTexture *FindHostTextureLocked(u32 texture_va) {
  if (auto p = g_header_page_slot.find(texture_va); p != g_header_page_slot.end()) {
    auto pit = g_textures.find(p->second);
    if (pit != g_textures.end() && pit->second && pit->second->texture)
      return pit->second.get();
  }
  auto it = g_textures.find(texture_va);
  return it != g_textures.end() ? it->second.get() : nullptr;
}'''
        text = replace_once(text, old, old + '''

HostTexture *FindPresentTextureLocked(u32 texture_va, const TextureFetch &fetch) {
  u32 desc[6];
  MaskedDesc(fetch, desc);
  auto valid = [](const HostTexture *texture) {
    return texture && texture->texture && texture->slot != kInvalidDescriptor &&
           texture->dimension == TextureDimension::Tex2D && !texture->stacked;
  };
  HostTexture *texture = FindHostTextureLocked(texture_va);
  if (valid(texture) && SameData(texture->desc, desc))
    return texture;
  texture = ResolvedAlias(texture_va, fetch, desc);
  if (valid(texture) && texture->gpu_written)
    return texture;
  HostTexture *best = nullptr;
  for (const auto &[va, candidate] : g_textures) {
    HostTexture *t = candidate.get();
    if (valid(t) && t->gpu_written && SameData(t->desc, desc)) {
      if (!best || t->used_frame >= best->used_frame)
        best = t;
    }
  }
  return best;
}

uint32_t PresentTextureSlotLocked(HostTexture &texture, const TextureFetch &fetch) {
  return SlotForSwizzle(texture, fetch.Swizzle());
}

plume::RenderTextureViewDesc PresentTextureViewLocked(const HostTexture &texture, const TextureFetch &fetch) {
  auto view = texture.view_desc;
  view.componentMapping = SwizzleMapping(fetch.Swizzle(), texture.view_swap_red_blue, texture.host_format);
  return view;
}
''')
    elif relative == Path('render/draw.h'):
        text = replace_once(text, 'namespace renut::gpu {', 'namespace renut::gpu {\n\nstruct TextureFetch;')
        text = replace_once(text, 'PresentImage FrontBufferImageLocked(u32 texture_va);',
                            'PresentImage FrontBufferImageLocked(u32 texture_va, const TextureFetch *present_fetch = nullptr);')
    elif relative == Path('render/draw.cpp'):
        text = replace_once(text, 'PresentImage FrontBufferImageLocked(u32 texture_va) {',
                            'PresentImage FrontBufferImageLocked(u32 texture_va, const TextureFetch *present_fetch) {')
        start = text.index('PresentImage FrontBufferImageLocked(')
        head, tail = text[:start], text[start:]
        tail = replace_once(tail, '  image.descriptor = texture->slot;', '''  image.descriptor = present_fetch ? PresentTextureSlotLocked(*texture, *present_fetch) : texture->slot;
  if (image.descriptor == kInvalidDescriptor)
    return PresentImage{};
  const auto present_view = present_fetch ? PresentTextureViewLocked(*texture, *present_fetch) : texture->view_desc;''')
        tail = replace_once(tail, 'DepthHandOverSlotLocked(*texture, texture->view_desc.componentMapping, nullptr)',
                            'DepthHandOverSlotLocked(*texture, present_view.componentMapping, nullptr)')
        text = head + tail
    elif relative == Path('backend/video.h'):
        old = '  uint32_t last_front_buffer = 0;'
        text = replace_once(text, old, old + '\n  uint32_t last_front_buffer_fetch[6] = {};\n  uint32_t last_front_buffer_rect[2] = {};')
    elif relative == Path('d3d/hooks/device.cpp'):
        text = replace_once(text, '      image = FrontBufferImageLocked(front_buffer);', '''      TextureFetch fetch{};
      for (u32 i = 0; i < 6; ++i) fetch.dword[i] = scanout_fetch[i];
      HostTexture *resolved = FindPresentTextureLocked(front_buffer, fetch);
      image = resolved ? FrontBufferImageLocked(resolved->guest_va, &fetch) : PresentImage{};
      if (resolved && image.texture && scanout_rect[0] && scanout_rect[1]) {
        const uint32_t sw = std::min(image.width, resolved->scale.Size(scanout_rect[0]));
        const uint32_t sh = std::min(image.height, resolved->scale.Size(scanout_rect[1]));
        if (sw && sh) {
          image.source_width = sw;
          image.source_height = sh;
        }
      }''')
        text = replace_once(text, '''      if (image.texture)
        State().last_front_buffer = front_buffer;''', '''      if (image.texture) {
        State().last_front_buffer = resolved->guest_va;
        std::copy(scanout_fetch.begin(), scanout_fetch.end(), State().last_front_buffer_fetch);
        std::copy(scanout_rect.begin(), scanout_rect.end(), State().last_front_buffer_rect);
      }''')
    elif relative == Path('backend/present.cpp'):
        text = replace_once(text, '''  PresentImage image =
      s.guest_ready && s.last_front_buffer ? FrontBufferImageLocked(s.last_front_buffer) : PresentImage{};''', '''  PresentImage image;
  if (s.guest_ready && s.last_front_buffer) {
    TextureFetch fetch{};
    for (u32 i = 0; i < 6; ++i) fetch.dword[i] = s.last_front_buffer_fetch[i];
    if (HostTexture *texture = FindPresentTextureLocked(s.last_front_buffer, fetch)) {
      image = FrontBufferImageLocked(texture->guest_va, &fetch);
      if (image.texture && s.last_front_buffer_rect[0] && s.last_front_buffer_rect[1]) {
        const uint32_t sw = std::min(image.width, texture->scale.Size(s.last_front_buffer_rect[0]));
        const uint32_t sh = std::min(image.height, texture->scale.Size(s.last_front_buffer_rect[1]));
        if (sw && sh) {
          image.source_width = sw;
          image.source_height = sh;
        }
      }
    }
  }''')
        old = '  if (requested == c.served_render || !image || !image->texture || image->descriptor == kInvalidDescriptor)'
        text = replace_once(text, old, '''  static uint64_t traced_request = 0;
  if (requested != c.served_render && requested != traced_request) {
    traced_request = requested;
    RGPU_INFO("[watchdogs capture] request {}, source {}, descriptor {}, size {}x{}", requested,
              image && image->texture, image ? image->descriptor : kInvalidDescriptor,
              image ? image->width : 0, image ? image->height : 0);
  }
''' + old)
        old = '  const bool ok = CaptureFrameLocked(s, *image, out);'
        text = replace_once(text, old, old + '''
  RGPU_INFO("[watchdogs capture] request {} completed {}, size {}x{}", requested, ok, out.width, out.height);''')
    return text
