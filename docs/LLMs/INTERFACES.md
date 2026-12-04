# INTERFACES: Ryzentosh-PLATFORM

External contracts: IOKit classes and properties, user-client selectors, plist keys, files installed, interfaces consumed from other Ryzentosh repos.

**Provided:** `RyzentoshPlatform.kext`, bundle id `org.ryzentosh.platform`.
- USB port map: IOKit personalities `<model>-<controller>` (e.g. `MacPro7,1-XH00`) (class `AppleUSBHostMergeProperties`, provider class `AppleUSBXHCIPCI`, `IONameMatch` = the controller's ACPI name: `XH00`, `XHC0`, `XHC1`, `XHC2`; `model` = the SMBIOS model name, required by Apple's matching). They merge `port-count` and `ports` (entries `usb-port-number`, `UsbConnector`, optionally `kUSBCompanionIndex`) onto the controller, the same interface Apple's `AppleUSBHostPlatformProperties` uses. No code, no user client, no registry output of our own.
- Requires Apple's `com.apple.driver.AppleUSBHostMergeProperties` 1.2 and `com.apple.kpi.iokit` 23.0.0. No Lilu dependency.

**Consumed (planned):**
- VirtualSMC (Lilu-based, upstream): sensor keys, each backed by real hardware state or absent (ADR-0003).
- Ryzentosh-ACPI SSDTs: EC/USBX and the sleep SSDT.
- OpenCore config data from Ryzentosh-EFI where a RestrictEvents job becomes configuration.
