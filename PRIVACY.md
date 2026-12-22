# Owlmanac Studio: Privacy Policy

Last updated: 22 December 2026

Owlmanac Studio ("the app") is a private, internal publishing tool. It is used only by the owner of the YouTube channel **Owlmanac** to upload that channel's own original videos and to read that channel's own performance statistics. The app has no other users and no public sign-up.

## What the app accesses
The app uses YouTube API Services (YouTube Data API v3 and YouTube Analytics API) with these permissions, granted by the channel owner:
- `youtube.upload`: uploads the channel's own videos, sets their titles, descriptions, tags and thumbnails, and marks them as altered or synthetic content.
- `youtube.readonly`: reads the channel's own basic details (name, ID, video count).
- `yt-analytics.readonly`: reads the channel's own video statistics (views, average percentage viewed, likes, subscribers gained).

The app does not access any other person's account, channel, comments, subscriptions or personal data.

## How data is used
Statistics are used only to decide which kinds of video the channel makes next.

## Storage and sharing
- **Credentials.** The OAuth refresh token is stored as an encrypted GitHub Actions secret that only the owner can set. It is never published, logged or shared.
- **Statistics.** Video IDs, titles and aggregated statistics of the channel's own videos are kept in the project's state files for up to the life of the project.
- **Sharing.** No data is sold, shared with third parties, or used for advertising.

## Retention and deletion
The owner can delete the stored data at any time by deleting the state files and the GitHub secret. Access can be revoked at any time at https://myaccount.google.com/permissions. When access is revoked, the app can no longer reach the channel, and the owner deletes the stored statistics within 30 days.

## Third-party terms
By using this app you agree to be bound by the YouTube Terms of Service: https://www.youtube.com/t/terms
Google's Privacy Policy applies to data processed by Google: https://policies.google.com/privacy

## Contact
For questions about this policy, open an issue at https://github.com/Akshatp5754h/owlmanac-studio/issues
