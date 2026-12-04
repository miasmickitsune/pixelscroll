# Pixelscroll 0.6.3 thumbnail QA

1. Projects: choose **Add cover** on a project card; select a PNG/JPEG/WebP image.
2. Confirm the card displays it without reopening the app.
3. Choose **Change cover** and upload a different image; confirm the old one is replaced.
4. Open the project, click **Remove thumbnail**, and confirm the original genre artwork returns.
5. Cancel an Add/Change file picker; confirm the button does not get stuck at "Uploading…".
6. Try an invalid file or one over 10 MB; confirm a useful error and no existing thumbnail loss.
7. Back up a project **with a thumbnail**, restore as a copy, and confirm both cards show the thumbnail.
8. Restart Pixelscroll and confirm project thumbnails persist.
9. Confirm old projects without thumbnails display the original Storyteller/Explainer/Comic dub artwork.

The image is normalized to WebP at up to 1600 × 900 pixels. The entire source image is retained at scaled resolution; the library card crops only its display. A copy of your original image remains useful if you want to recrop later.
