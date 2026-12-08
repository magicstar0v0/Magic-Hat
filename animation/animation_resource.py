from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap, QImage, QTransform


from PIL import Image

from io import BytesIO


from core.direction import Direction





class AnimationResource:


    def __init__(
            self,
            source,
            scale=1.0
    ):


        self.frames = []


        self.load(
            source,
            scale
        )





    def load(
            self,
            source,
            scale
    ):



        # =====================
        # GIF
        # =====================

        if isinstance(source,str) and source.endswith(".gif"):


            gif = Image.open(source)



            while True:


                frame = gif.convert(
                    "RGBA"
                )



                if scale != 1:


                    frame = frame.resize(

                        (
                            int(frame.width * scale),
                            int(frame.height * scale)
                        ),

                        Image.Resampling.NEAREST

                    )



                buffer = BytesIO()



                frame.save(

                    buffer,

                    "PNG"

                )



                image = QImage()



                image.loadFromData(

                    buffer.getvalue()

                )



                self.frames.append(

                    QPixmap.fromImage(image)

                )



                try:


                    gif.seek(

                        gif.tell()+1

                    )


                except EOFError:


                    break





        # =====================
        # PNG序列
        # =====================

        elif isinstance(source,list):


            for img in source:


                pixmap = QPixmap(img)



                if scale != 1:


                    pixmap = pixmap.scaled(

                        int(
                            pixmap.width()*scale
                        ),

                        int(
                            pixmap.height()*scale
                        ),


                        Qt.AspectRatioMode.KeepAspectRatio,


                        Qt.TransformationMode.FastTransformation

                    )


                self.frames.append(

                    pixmap

                )





    # =====================
    # 根据方向返回帧
    # =====================

    def get_frames(
            self,
            direction
    ):



        if direction == Direction.RIGHT:


            return self.frames





        flipped = []



        for frame in self.frames:


            flipped.append(

                frame.transformed(

                    QTransform().scale(

                        -1,

                        1

                    )

                )

            )



        return flipped