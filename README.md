# PHP Compatibility Checker (MVP source)

Windows desktop GUI for checking PHP source code with PHPCompatibility and PHP_CodeSniffer.

## MVP features
- Select a project folder.
- Select a target PHP version (7.3–8.5).
- Exclude folders such as `vendor`, `cache`, `tmp`.
- Run a static compatibility scan.
- Create and open an HTML report next to the selected project folder.

## Build
The GitHub Actions workflow in `.github/workflows/build-windows.yml` builds a portable Windows x64 folder and ZIP. It bundles the PHP CLI runtime, PHP_CodeSniffer, PHPCompatibility, and the Python GUI runtime. No PHP or Composer installation is required on the computer running the finished application.

This is an initial MVP scaffold. The Windows build still needs to be run and tested on a real Windows machine before it should be considered a release. Static analysis cannot guarantee runtime compatibility or the availability of PHP extensions on a hosting provider.
