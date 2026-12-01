# How the project (CURNT.) started

Summer 2026 (late July) – I had surgery and was bored because I had to lie around.

I needed a project and decided to dive deeper into Home Assistant, which had been running for years but was poorly configured when it came to making life in my apartment more comfortable. I had never really had enough time to do something about it. I had just kept adding more and more devices and integrations. It did what it was supposed to do, but with all that data and all those possibilities, it could be much more useful than it was.

So I created automations and things like that, but what I was missing was a good way of presenting the data to me.

Don't get me wrong, the HA dashboards and app are great, but they don't meet my needs. I'm bombarded with data I don't need at that particular moment just to get an overview. I also didn't want to use a tablet, as it would be too inconvenient for my daily use, and I didn't want to play around with my phone all the time. I needed something more intelligent that gives me the data or information I want to know right now.

For example, what I want to know in the morning is the weather for the day. When will it rain, or will it stay dry so I can take my bike to work? Otherwise, when is the next bus leaving from my bus stop? Are there any disruptions to the bus service, weather warnings or emergency alerts?

Another thing I want to know during summer is when I can let fresh air into my apartment. Basically, when is it cooler outside than inside, and when should I close the windows again? This information should also only be displayed during hot weather, as it would be irrelevant in autumn (partly), winter or spring (partly).

As I said, I wanted an intelligent solution tailored to my needs. Furthermore, I wanted some gimmicks, such as displaying the status of my 3D printer, and I wanted a display that shows me the Spotify track currently playing in the room I'm in.

I started with some research into what technology would be needed to create something like this.

It was very clear to me that a single display wouldn't be enough. As I said, if I'm listening to music, I want that information in the room where I'm listening to it. When I leave the apartment, I want information about the weather, buses and so on in the corridor.

I didn't want to configure everything on each individual device, and I didn't want to upload my data to the cloud just to display it locally.

First architectural decision: I needed a server/satellite design that runs locally.

The next question was which display technology made sense for this project. None of the information I wanted to display needed real-time updates. I also didn't want something that wastes energy but still wanted the information to be available whenever I needed it. Furthermore, an LCD/TFT display is always a light source, even when it's not needed.

One solution would have been to use presence sensors and activate the display only when needed, but that didn't seem like a good solution to me.

My choice was E-INK technology, and after some online research, I found some durable, reasonably priced 7.5" displays with fast refresh capabilities that work with my preferred hardware (Raspberry Pis).

I know that what I'm describing already exists: TRMNL, or in my case, a locally hosted TRMNL BYOD setup. But as I said, I was bored, I wanted something I could customise to my needs, and I wanted to learn something new. In this case, how to vibe-code something like this and gain experience using AI.

Not in a scammy way like "Hey AI, build me TRMNL". I wanted to build it from scratch, based on my own requirements and needs, using AI as an implementation tool rather than as a way to copy something.

Furthermore, I wanted something that isn't part of TRMNL: LED lighting and a status indicator for the E-INK display, as one of my displays is located in a corridor without windows. This allows me to read the display without turning on the lights. I added addressable LEDs so I can do whatever I want with them, including changing their behaviour depending on what's shown on the display.

**CURNT. (Currently needed information) was born.**

I learned a lot about how to communicate with AI to get something useful out of it, and it took me way more hours than I had expected. When I wrote the original Printables description, AI made a rough estimate of 425 hours of development work up to that point. But I'll go into more detail about that later, if and when I release the main version of CURNT.

As this project has become more and more complex, I'm still optimising the UX and doing hardware tests. The main version of CURNT. isn't ready yet, as the feature list keeps growing. For example, a battery-powered ESP version, plant sensor integration, support for different E-INK panels (all 7.5") and so on.

## Why am I telling you about CURNT.?

Well, one flaw in my concept is that I still need my phone to control things I can see on the CURNT. displays, such as Spotify, and I want to reduce my screen time in general. Using the HA app or navigating through the Spotify app doesn't feel particularly convenient to me.

Then I saw [this Printables contest for Pimoroni Badgeware devices](https://www.printables.com/contest/536-pimoroni-badgeware-cyberdecks) and thought that these compact devices, with their small screens and well-designed buttons, could fill this gap.

I designed CURNT. in such a way that it's not only able to read data but also to control devices (some CURNT. displays already had buttons). However, until that point, I hadn't found an easy-to-use, reasonably priced device to fill the remote control gap.

So using CURNT. as the foundation was a logical decision from my point of view.

It can already work with different hardware platforms and different types of hardware, and it has all the data. The original satellite architecture also includes encrypted device communication. The only thing missing was an app for the Pimoroni Tufty 2350, and well... AI also helped me get this part done.

As I said, the main version of CURNT. isn't available yet, but I didn't just want to publish some models for the Badgeware devices. I also wanted to give you some ideas for how to actually use them.

So I created (AI did the Python work) a core version of CURNT. that only contains the parts needed to use Badgeware Tuftys as remote controls.

## CURNT Core

A local hub for intelligent music and smart home remotes.

CURNT Core is the part of the project that is now publicly available. Since version 0.7.3, the Tufty devices also communicate with the master over HTTPS with certificate validation. A single CURNT Core server can manage multiple remotes throughout your home.

- [Features and system requirements](README.md)
- [Installation](INSTALLATION.md)
- [Illustrated user guide](USER_GUIDE.md)
- [Security and current communication model](SECURITY.md)
