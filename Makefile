# Install target for AVD Feed + Connect.
#
# Used by the Flatpak manifests (the app module runs `make install`). PREFIX is
# the install prefix (/app inside a Flatpak). APP_ID defaults to FLATPAK_ID when
# building inside flatpak-builder, so the manifest never hardcodes the app id.

PREFIX ?= /usr
FLATPAK_ID ?= io.github.shakeelosmani.avd_feed_connect
APP_ID := $(FLATPAK_ID)
DESTDIR ?=

datadir := $(DESTDIR)$(PREFIX)/share
bindir  := $(DESTDIR)$(PREFIX)/bin
appdir  := $(datadir)/avd-feed-connect

.PHONY: install
install:
	install -d $(appdir)
	cp -r src/avd_feed_connect $(appdir)/avd_feed_connect
	find $(appdir)/avd_feed_connect -name __pycache__ -type d -exec rm -rf {} +
	install -Dm755 src/avdfeed.py      $(appdir)/avdfeed.py
	install -Dm755 src/avd_feed_gui.py $(appdir)/avd_feed_gui.py
	install -Dm755 avd-feed-connect    $(bindir)/avd-feed-connect
	install -Dm644 $(APP_ID).desktop $(datadir)/applications/$(APP_ID).desktop
	install -Dm644 $(APP_ID).metainfo.xml $(datadir)/metainfo/$(APP_ID).metainfo.xml
	install -Dm644 $(APP_ID).svg $(datadir)/icons/hicolor/scalable/apps/$(APP_ID).svg
	install -Dm644 $(APP_ID)-symbolic.svg $(datadir)/icons/hicolor/symbolic/apps/$(APP_ID)-symbolic.svg
	install -Dm644 $(APP_ID)-symbolic.svg $(appdir)/tray/$(APP_ID)-symbolic.svg
	install -Dm644 $(APP_ID)-symbolic.svg $(appdir)/tray/$(APP_ID)-symbolic
