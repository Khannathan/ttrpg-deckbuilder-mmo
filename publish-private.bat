@echo off
setlocal
cd /d "%~dp0"
echo Publish the committed game to a NEW private GitHub repository.
echo Target: Khannathan/ttrpg-deckbuilder-mmo
echo This is optional. To play, use start.bat instead.
if not exist ".git\HEAD" goto missing
where git >nul 2>&1 || goto missing
where gh >nul 2>&1 || goto missing
git rev-parse --verify HEAD >nul 2>&1 || goto missing
git remote | findstr . >nul && goto origin
gh auth status --hostname github.com || goto auth
gh api user --hostname github.com --jq ".login" | findstr /i /x /c:"Khannathan" >nul || goto auth
choice /M "Create this private repository and push the committed game"
if errorlevel 2 exit /b 0
set "GH_HOST=github.com"
gh repo create Khannathan/ttrpg-deckbuilder-mmo --private --source=. --remote=origin --push
if errorlevel 1 goto failed
echo Published. Open https://github.com/Khannathan/ttrpg-deckbuilder-mmo
pause
exit /b 0
:missing
echo Use the full extracted checkout with Git and GitHub CLI installed.
goto stop
:origin
echo A remote already exists. No changes made.
goto stop
:auth
echo Sign in as Khannathan using gh auth login, then try again.
goto stop
:failed
echo Check the GitHub CLI message above. Creation and upload are separate steps.
echo If creation succeeded but upload failed, check git remote -v before retrying.
:stop
pause
exit /b 1
