rule Suspicious_Packer_UPX { strings: $a = "UPX0" $b = "UPX1" condition: all of them }
rule Embedded_PowerShell { strings: $a = "powershell -enc" nocase condition: $a }
rule Base64_Blob { strings: $a = /[A-Za-z0-9+\/]{120,}={0,2}/ condition: $a }
rule Suspicious_API { strings: $a = "VirtualAllocEx" $b = "WriteProcessMemory" $c = "CreateRemoteThread"
  condition: 2 of them }