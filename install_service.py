# build.py
import subprocess
import sys
import os
from PIL import Image


def verify_icon():
    """Vérifie que l'icône existe et est valide"""
    icon_path = os.path.abspath("icon.ico")
    if not os.path.exists(icon_path):
        print(f"ERREUR: icon.ico non trouvé dans {icon_path}")
        return False

    try:
        # Vérifie que le fichier est une icône valide
        Image.open(icon_path)
        print(f"Icône trouvée et valide: {icon_path}")
        return icon_path
    except Exception as e:
        print(f"ERREUR: Le fichier icon.ico n'est pas une icône valide: {e}")
        return False


def main():
    print("Création de l'exécutable...")

    # Vérifie l'icône
    icon_path = verify_icon()
    if not icon_path:
        print("Erreur avec l'icône, arrêt du build")
        input("Appuyez sur Entrée pour quitter...")
        return

    try:
        # Obtient le chemin complet du script python
        script_path = os.path.abspath("overwatchservice.py")
        if not os.path.exists(script_path):
            print(f"ERREUR: {script_path} non trouvé!")
            return

        # Commande de build avec PyInstaller
        command = [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--onefile",
            "--noconsole",
            "--hidden-import=flask",
            "--hidden-import=cv2",
            "--hidden-import=numpy",
            "--hidden-import=sounddevice",
            "--hidden-import=PIL",
            f"--icon={icon_path}",  # Utilise le chemin complet
            "--name=Overwatch",
            script_path  # Utilise le chemin complet
        ]

        print("\nExécution de la commande:")
        print(" ".join(command))

        # Exécute PyInstaller
        subprocess.check_call(command)

        # Vérifie que l'exécutable a été créé
        exe_path = os.path.abspath(os.path.join("dist", "Overwatch.exe"))
        if os.path.exists(exe_path):
            print(f"\nExécutable créé avec succès à: {exe_path}")
        else:
            print("\nERREUR: L'exécutable n'a pas été créé!")

    except subprocess.CalledProcessError as e:
        print(f"\nErreur lors de l'exécution de PyInstaller: {e}")
        print(f"Code de retour: {e.returncode}")
        print(f"Output: {e.output if hasattr(e, 'output') else 'No output'}")
    except Exception as e:
        print(f"\nErreur inattendue: {e}")
    finally:
        input("\nAppuyez sur Entrée pour quitter...")


if __name__ == "__main__":
    main()