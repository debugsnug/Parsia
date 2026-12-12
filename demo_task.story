SCENE mansion
CHARACTER butler

do serve_tea

task serve_tea:
    butler SAY "Your tea, sir."
    WAIT 2
    butler SAY "Enjoy."

ENTER butler
do serve_tea
EXIT butler
