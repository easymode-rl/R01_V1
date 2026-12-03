import subprocess
def run_native(binary, *arguments, commands):
    result=subprocess.run([binary,*arguments],input=''.join(commands)+'Q\n',text=True,
                          capture_output=True,check=True,timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
    return result.stdout
