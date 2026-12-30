import os, threading, webbrowser, tkinter as tk
from tkinter import messagebox
from pathlib import Path
from factory.core import Factory

def main():
    factory = Factory()
    root = tk.Tk()
    root.title("AI Video Factory")
    root.geometry("520x320")
    root.configure(bg="#0b1020")
    title = tk.Label(root,text="AI VIDEO FACTORY",font=("Segoe UI",22,"bold"),fg="#eaf2ff",bg="#0b1020")
    title.pack(pady=(28,4))
    subtitle = tk.Label(root,text="Local-first Shorts production • research • scheduling • analytics",fg="#9eb0d0",bg="#0b1020")
    subtitle.pack(pady=(0,22))
    status = tk.Label(root,text="Starting local engine…",fg="#b9d8ff",bg="#0b1020")
    status.pack(pady=8)
    def launch():
        try:
            from server.app import app, start_background_services
            start_background_services(factory)
            host=os.getenv("FACTORY_HOST","127.0.0.1"); port=int(os.getenv("FACTORY_PORT","8765"))\n            threading.Thread(target=lambda:app.run(host=host,port=port,debug=False,use_reloader=False),daemon=True).start()
            status.config(text="Engine running at http://127.0.0.1:8765")
            root.after(900,lambda:webbrowser.open("http://127.0.0.1:8765"))
        except Exception as exc: messagebox.showerror("Startup failed",str(exc))
    def open_data():
        import os
        os.startfile(str(factory.data)) if hasattr(os,"startfile") else webbrowser.open(factory.data.as_uri())
    tk.Button(root,text="Open Video Factory Dashboard",command=launch,bg="#70b7ff",fg="#081226",font=("Segoe UI",12,"bold"),relief="flat",padx=20,pady=12).pack(pady=14)
    tk.Button(root,text="Open data / settings folder",command=open_data,bg="#1b2944",fg="#eaf2ff",relief="flat",padx=20,pady=9).pack()
    tk.Label(root,text="No paid AI subscription required. Local Ollama and Piper are optional.",fg="#8394b5",bg="#0b1020").pack(side="bottom",pady=20)
    root.mainloop()

if __name__ == "__main__": main()
