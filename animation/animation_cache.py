from animation.animation_resource import AnimationResource




class AnimationCache:


    def __init__(self):

        self.cache={}




    def get(
            self,
            name
    ):

        return self.cache.get(name)





    def load(
            self,
            name,
            source,
            scale
    ):


        if name in self.cache:

            return self.cache[name]



        resource = AnimationResource(

            source,

            scale

        )


        self.cache[name]=resource



        return resource