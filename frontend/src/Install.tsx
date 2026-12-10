import { useEffect, useState } from "react";

type Prompt = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> };

export const isInstalled = () => window.matchMedia("(display-mode: standalone)").matches || (navigator as Navigator & { standalone?: boolean }).standalone === true;

/** Help parents put the app on the home screen. Shows nothing once it is installed. */
export default function InstallHelp() {
  const [prompt, setPrompt] = useState<Prompt | null>(null);
  const [installed, setInstalled] = useState(isInstalled());
  useEffect(() => {
    const before = (e: Event) => { e.preventDefault(); setPrompt(e as Prompt); };
    const done = () => setInstalled(true);
    window.addEventListener("beforeinstallprompt", before); window.addEventListener("appinstalled", done);
    return () => { window.removeEventListener("beforeinstallprompt", before); window.removeEventListener("appinstalled", done); };
  }, []);
  if (installed) return <section aria-label="App"><h2>App</h2><p>This app is installed on your phone.</p></section>;
  const ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
  return (
    <section aria-label="Install the app">
      <h2>Put Rayan on your phone</h2>
      {prompt && <p><button onClick={async () => { await prompt.prompt(); setPrompt(null); }}>Install the app</button></p>}
      {ios && <p>On iPhone: open this page in Safari, tap the Share button, then choose <strong>Add to Home Screen</strong>.</p>}
      {!ios && !prompt && <p>On Android: open the browser menu and choose <strong>Install app</strong> or <strong>Add to Home screen</strong>.</p>}
      <p><small>It opens like any other app and keeps you signed in on this phone.</small></p>
    </section>
  );
}
