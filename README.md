# LinguaDesk V1.3 – iPhone QA (not production)

This repository contains the standalone, public application deployment package only. The package contains 206 static files, no business data, documents, credentials, recordings, or meeting records. The GitHub Pages site is for real-device acceptance testing, not a production release. No login is required to use the test site.

The workflow checks the SHA-256 of the exact ZIP, extracts it unchanged, and publishes only the extracted files. The app uses on-device browser inference, local files and storage, and user-initiated exports. Initial download of public model/runtime assets requires network access; iOS behavior and performance are not yet certified.

Archive SHA-256: `d9ab9b2c7bc9143afbfdf96903fe92cad54b8ad29763c112c2cdd9022918c135`.

Do not upload meeting materials or exports to this repository. Keep V1.2 and the existing V1.3 site unchanged. Do not promote this version to production until the iPhone acceptance checklist is completed.
