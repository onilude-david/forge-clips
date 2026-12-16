# The studio on the church laptop

Written 16 December 2026. The studio has only run on the laptop it was built on, so set this up with someone who can read
an error message, a few days before a service.

## The laptop

Windows 11, 16 GB of memory, and 40 GB free. Keep it plugged in while it works. A camera file of a full service is often
20 to 40 GB: leave it on its own drive, the studio reads it from there.

## Setting it up, once

1. Copy the whole **The Forge** folder into the user's own folder. `design-systems` must come with `projects`.
2. Install the Forge fonts: select them, right-click, **Install**. The studio needs Champion HTF Welterweight, Tusker Grotesk 5800
   Super, Montserrat Black and Montserrat SemiBold.
3. Open PowerShell in `projects\forge-clips` and run this. It may ask to be run again after Python is installed.

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1 -Voice -Words
```

4. Install Claude Code and sign in, for suggested moments and post text. Without it, moments are found by sound only.
5. Put every **MUST FIX** right. **BETTER** can wait.

## Every Sunday

1. Double-click **Start the studio.cmd** and keep its window open.
2. Add the camera file. Write the sermon title and who is preaching exactly as they should be read: they stand in every clip.
3. Leave it to read. Come back, choose, cut, and let the lead approve.
4. Save the approved videos. Send them as **documents** in WhatsApp, or through Google Drive. Sent as a normal video, WhatsApp
   squeezes them and the picture goes soft.

## Filming, for a sharper picture

- The phone on a stand, in **normal Video, 4K, 30 frames**. Not Cinematic mode: it records less detail and blurs edges by guesswork.
- Move the phone closer instead of zooming with two fingers. Use the 1x or the phone's own telephoto button.
- Light on his face, and less of the bright wall behind him. Most of the softness in a phone picture comes from too little light.
- A sound recording from the mixer is the biggest step up for his voice and the instruments.

## When something goes wrong

| What you see | What to do |
|---|---|
| "This laptop is almost full" | Forge look, **Make space**. It never removes recordings, choices or finished clips |
| "This stopped before it finished" | **Carry on** |
| The laptop went off in the middle | Open the studio again. It carries on by itself |
| "... is damaged" | Close the studio. Open the newest zip in `backups`, copy that message's files back into `messages`, open it again |
| Anything else | Run `python scripts\doctor.py` in this folder and read what it says |
