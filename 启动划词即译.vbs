' 双击启动「划词即译」，不弹出黑色控制台窗口
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = scriptDir
shell.Run "pythonw.exe """ & scriptDir & "\quick_translate.py""", 0, False
