on run
    set launcher to POSIX path of (path to resource "start-local-mac")
    try
        with timeout of 420 seconds
            do shell script quoted form of launcher
        end timeout
        do shell script "/usr/bin/open https://localhost:8443/"
    on error reason
        display alert "Apsis couldn’t open" message reason as warning buttons {"Close"} default button "Close"
    end try
end run
