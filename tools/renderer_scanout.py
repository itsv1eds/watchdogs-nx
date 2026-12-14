from pathlib import Path


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Scanout adaptation target not found: ' + old[:90])
    return text.replace(old, new)


def adapt_scanout(text, relative):
    # Newer renut_engine (BanhMi Waves 37-44) natively provides FrontBufferImageLocked(va, front_fetch, &resolved_va).
    if relative in (Path('render/textures.h'), Path('render/textures.cpp'),
                    Path('render/draw.h'), Path('render/draw.cpp'),
                    Path('backend/video.h'), Path('backend/present.cpp')):
        return text
    if relative == Path('d3d/hooks/device.cpp'):
        text = replace_once(text, '      image = FrontBufferImageLocked(front_buffer);', '''      d3d::TextureFetchConstant fetch_const{};
      for (u32 i = 0; i < 6; ++i) fetch_const.dword[i] = scanout_fetch[i];
      u32 resolved_va = front_buffer;
      image = FrontBufferImageLocked(front_buffer, &fetch_const, &resolved_va);
      if (image.texture && scanout_rect[0] && scanout_rect[1]) {
        if (HostTexture *resolved = FindHostTextureLocked(resolved_va)) {
          const uint32_t sw = std::min(image.width, resolved->scale.Size(scanout_rect[0]));
          const uint32_t sh = std::min(image.height, resolved->scale.Size(scanout_rect[1]));
          if (sw && sh) {
            image.source_width = sw;
            image.source_height = sh;
          }
        }
      }''')
        text = replace_once(text, '''      if (image.texture)
        State().last_front_buffer = front_buffer;''', '''      if (image.texture)
        State().last_front_buffer = resolved_va;''')
    return text
