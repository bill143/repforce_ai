1\. The Output Artifacts (The Files)

When you build the app, the CI/CD pipeline generates specific files:





Artifact Type		Extension		Platform		Purpose



Android Bundle		.aab			Android			The modern format for Google Play. It optimizes the size for each rep's specific phone.

iOS Package		.ipa			iOS			The signed binary for iPhones, distributed via Apple Business Manager or TestFlight.

Mapping File		mapping.txt		Both			Crucial: Used to "translate" crashes. Since the code is scrambled (obfuscated), this file helps developers read the crash logs.







2\. Code Hardening (Anti-Reverse Engineering)

If a competitor downloads the Repforce app, they shouldn't be able to see your code. We use "Obfuscation" to scramble the logic.



Android (R8/ProGuard/DexGuard):



Renames your functions (e.g., calculateOptimalRoute() becomes a()).



String Encryption: Encrypts hardcoded API URLs and keys within the binary so they don't appear in a plain-text search of the file.



iOS (Swift Shield/LLVM):



Uses "Control Flow Flattening" to turn logical if/else statements into a complex "spaghetti" of jumps that AI de-compilers struggle to read.



3\. The Digital Signature (Trust \& Integrity)

Every build must be "Signed" to prove it came from you and hasn't been modified by a hacker.



Android Keystore: A .jks file containing a private key. Warning: If you lose this, you can never update your app again.



iOS Provisioning Profile: Links your App ID, Developer Certificate, and a list of allowed devices (for private enterprise distribution).



4\. CI/CD Workflow (How it’s built)

Instead of building on a laptop, a "Build Agent" (like GitHub Actions or GitLab Runner) follows this recipe:



\# Simplified Build Script logic

1\. Checkout Code: Pull latest Repforce source from Git.

2\. Inject Secrets: Fetch the Sage API Keys and Signing Certificates from a "Secret Vault."

3\. Run Unit Tests: Ensure the "Offline Sync" logic isn't broken.

4\. Compile \& Obfuscate: Run 'gradlew bundleRelease' (Android) or 'xcodebuild' (iOS).

5\. Sign: Apply the digital signature to the .aab or .ipa file.

6\. Distribute: Automatically upload to 'Firebase App Distribution' for internal testing or 'Google Play Console' for the reps.







