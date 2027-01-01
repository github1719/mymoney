@echo off
setlocal

REM Cleanly stops the MyMoney Uvicorn server running on port 8000.

echo Stopping MyMoney server on port 8000...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$conns = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue; " ^
  "if (-not $conns) { Write-Output 'No server is listening on port 8000.'; exit 0 }; " ^
  "$pids = $conns | Select-Object -ExpandProperty OwningProcess -Unique; " ^
  "foreach ($procId in $pids) { " ^
  "  $p = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $procId) -ErrorAction SilentlyContinue; " ^
  "  if ($p -and ($p.CommandLine -match 'app\.main:app' -or $p.Name -match '^python')) { " ^
  "    Stop-Process -Id $procId -Force; Write-Output ('Stopped MyMoney process PID ' + $procId); " ^
  "  } else { " ^
  "    Write-Output ('Skipped PID ' + $procId + ' (does not appear to be MyMoney).'); " ^
  "  } " ^
  "}"

endlocal
