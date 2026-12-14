// watchdogs - ReXGlue Recompiled Project
//
// Customize your app by overriding virtual hooks from rex::ReXApp.

#pragma once

#include <rex/rex_app.h>
#include <rex/filesystem.h>
#include <stdexcept>
#if BANJO_RENUT_RENDERER
#include "renut_engine/dlc_install.h"
#include "renut_engine/gpu/overlay/app_integration.h"
#include "renut_engine/gpu/banjo_renut_capture.h"
#include "native/nfsmw_nativo_captura.h"
#endif

class WatchdogsApp : public rex::ReXApp {
 public:
  using rex::ReXApp::ReXApp;

  static std::unique_ptr<rex::ui::WindowedApp> Create(
      rex::ui::WindowedAppContext& ctx) {
    return std::unique_ptr<WatchdogsApp>(new WatchdogsApp(ctx, "watchdogs",
        PPCImageConfig));
  }

  // This release starts at game.xex. Do not rename or execute the disc launcher.
  void OnLoadXexImage(std::string& image) override { image = "game:\\game.xex"; }

#if BANJO_RENUT_RENDERER
  void OnPreSetup(rex::RuntimeConfig& config) override {
    renut::gpu::ConfigureRuntime(config);
  }

  std::unique_ptr<rex::ui::ImmediateDrawer> OnCreateImmediateDrawer() override {
    return renut::gpu::CreateOverlayDrawer();
  }

  std::optional<rex::PathConfig> OnFinalizePaths(
      const rex::PathConfig& paths,
      std::function<void(rex::PathConfig)> resume) override {
    renut::dlc::SetUserDataRoot(paths.user_data_root);
    if (!renut::gpu::StartRenderer(app_context(), [this] { return imgui_drawer(); }))
      throw std::runtime_error("Watch Dogs renderer initialization failed");
    return rex::ReXApp::OnFinalizePaths(paths, std::move(resume));
  }

  void OnWindowPixelSizeChanged(uint32_t width, uint32_t height) override {
    rex::ReXApp::OnWindowPixelSizeChanged(width, height);
    renut::gpu::OnWindowResized();
  }

  void OnPostSetup() override {
    renut::dlc::InstallPackages(runtime());
    nfsmw::captura::Arrancar(nfsmw::captura::Capturador(
        [](rex::ui::RawImage& image) { return renut::gpu::CaptureFrame(image); }));
  }

  void OnShutdown() override {
    renut::gpu::ShutdownRenderer();
    nfsmw::captura::Parar();
  }
#endif

  void OnConfigurePaths(rex::PathConfig& paths) override {
    const auto folder = rex::filesystem::GetExecutableFolder();
    paths.config_path = folder / "watchdogs.toml";
    if (paths.game_data_root.empty()) {
      std::error_code error;
      const auto game = folder / "game_root";
      if (std::filesystem::is_directory(game, error))
        paths.game_data_root = game;
    }
    if (paths.update_data_root.empty()) {
      std::error_code error;
      const auto update = folder / "update";
      if (std::filesystem::is_directory(update, error))
        paths.update_data_root = update;
    }
  }

  // Override virtual hooks for customization:
  // void OnPostInitLogging() override {}
  // void OnPreSetup(rex::RuntimeConfig& config) override {}
  // void OnPostLoadXexImage() override {}
  // void OnPostSetup() override {}
  // void OnCreateDialogs(rex::ui::ImGuiDrawer* drawer) override {}
  // std::unique_ptr<rex::ui::ImGuiDialog> CreateAchievementsOverlay() override;
  // std::unique_ptr<rex::ui::AchievementNotificationDialog>
  // CreateAchievementNotificationDialog() override;
  // void OnShutdown() override {}
};
