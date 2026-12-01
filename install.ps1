# DnD-CharBuilder: для старых лаунчеров, уберётся в следующем выпуске. Их «Обновить» проверяет в корне среза
# install.ps1, install-window.ps1 и install-common.ps1 и зовёт корневой install.ps1; установщик теперь в папке install.
# Все аргументы — настоящему установщику, код выхода — его.
& (Join-Path $PSScriptRoot 'install\install.ps1') @args
exit $LASTEXITCODE
